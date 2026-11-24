"""
Streaming Service with Checkpoint/Resume for Unlimited Token Generation.

This service enables:
1. Streaming LLM responses chunk-by-chunk (no token limit blocking)
2. Checkpoint saving at regular intervals
3. Auto-resume from last checkpoint if interrupted
4. CEO monitoring of streaming progress
5. Multi-chunk generation for very long outputs
"""

import json
import time
import logging
import asyncio
from datetime import datetime, timezone
from typing import AsyncIterator, Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Agent, Task, RoleAssignment
from app.services.llm_client import chat_completion_stream, _get_client, fetch_model_info
from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class StreamingCheckpoint:
    """Manages checkpoint state for streaming tasks."""
    
    def __init__(self, task_id: int, agent_id: int):
        self.task_id = task_id
        self.agent_id = agent_id
        self.chunks: list[str] = []
        self.full_content: str = ""
        self.token_count: int = 0
        self.chunk_count: int = 0
        self.last_checkpoint_time: datetime | None = None
        self.is_complete: bool = False
        self.error: str | None = None
        self.metadata: dict[str, Any] = {}
    
    def add_chunk(self, content: str):
        """Add a content chunk and update state."""
        self.chunks.append(content)
        self.full_content += content
        self.chunk_count += 1
        # Rough token estimation (4 chars ≈ 1 token)
        self.token_count += len(content) // 4
        self.last_checkpoint_time = datetime.now(timezone.utc)
    
    def save_checkpoint(self) -> dict:
        """Serialize checkpoint state."""
        return {
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "chunks": self.chunks[-100:],  # Keep last 100 chunks to save memory
            "full_content": self.full_content,
            "token_count": self.token_count,
            "chunk_count": self.chunk_count,
            "last_checkpoint_time": self.last_checkpoint_time.isoformat() if self.last_checkpoint_time else None,
            "is_complete": self.is_complete,
            "error": self.error,
            "metadata": self.metadata,
        }
    
    @classmethod
    def load_checkpoint(cls, data: dict) -> "StreamingCheckpoint":
        """Deserialize checkpoint state."""
        checkpoint = cls(data["task_id"], data["agent_id"])
        checkpoint.chunks = data.get("chunks", [])
        checkpoint.full_content = data.get("full_content", "")
        checkpoint.token_count = data.get("token_count", 0)
        checkpoint.chunk_count = data.get("chunk_count", 0)
        checkpoint.is_complete = data.get("is_complete", False)
        checkpoint.error = data.get("error")
        checkpoint.metadata = data.get("metadata", {})
        return checkpoint
    
    def get_content(self) -> str:
        """Get accumulated content so far."""
        return self.full_content
    
    def get_progress(self) -> dict:
        """Get progress information."""
        return {
            "token_count": self.token_count,
            "chunk_count": self.chunk_count,
            "is_complete": self.is_complete,
            "has_error": self.error is not None,
        }


class StreamingTaskManager:
    """
    Manages streaming task execution with checkpoint/resume.
    
    Features:
    - Streams LLM responses in real-time
    - Saves checkpoints every N chunks
    - Auto-resumes from checkpoint on interruption
    - Supports multi-chunk generation (unlimited tokens)
    - CEO can monitor progress in real-time
    """
    
    def __init__(self, db_session: AsyncSession):
        self.db = db_session
        self.active_streams: dict[int, StreamingCheckpoint] = {}
        self.checkpoint_interval = 10  # Save checkpoint every 10 chunks
        self.max_chunk_tokens = 4000  # Max tokens per chunk before continuing
    
    async def stream_with_checkpoint(
        self,
        task_id: int,
        agent: Agent,
        messages: list[dict],
        temperature: float | None = None,
        max_tokens: int | None = None,
        top_p: float | None = None,
    ) -> AsyncIterator[dict]:
        """
        Stream LLM response with automatic checkpointing.
        
        Yields:
            Dict with {
                "chunk": str,
                "full_content": str,
                "token_count": int,
                "chunk_count": int,
                "progress": float (0-1),
                "done": bool,
            }
        """
        # Create or load checkpoint
        checkpoint = StreamingCheckpoint(task_id, agent.id)
        self.active_streams[task_id] = checkpoint
        
        # Check if we have a saved checkpoint to resume from
        if agent.last_checkpoint and isinstance(agent.last_checkpoint, dict):
            saved_checkpoint = agent.last_checkpoint.get(f"task_{task_id}")
            if saved_checkpoint:
                logger.info(f"Resuming task {task_id} from checkpoint")
                checkpoint = StreamingCheckpoint.load_checkpoint(saved_checkpoint)
                # Yield resume notification
                yield {
                    "chunk": "",
                    "full_content": checkpoint.get_content(),
                    "token_count": checkpoint.token_count,
                    "chunk_count": checkpoint.chunk_count,
                    "resumed": True,
                    "done": False,
                }
        
        try:
            # Stream from LLM
            async for chunk_data in chat_completion_stream(
                agent=agent,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                top_p=top_p,
            ):
                if chunk_data.get("content"):
                    checkpoint.add_chunk(chunk_data["content"])
                    
                    # Yield progress update
                    yield {
                        "chunk": chunk_data["content"],
                        "full_content": checkpoint.get_content(),
                        "token_count": checkpoint.token_count,
                        "chunk_count": checkpoint.chunk_count,
                        "progress": min(1.0, checkpoint.token_count / (checkpoint.token_count + 500)),  # Estimate
                        "done": False,
                    }
                    
                    # Save checkpoint periodically
                    if checkpoint.chunk_count % self.checkpoint_interval == 0:
                        await self._save_checkpoint(agent, checkpoint, task_id)
                
                if chunk_data.get("done"):
                    checkpoint.is_complete = True
                    checkpoint.metadata["duration_ms"] = chunk_data.get("duration_ms", 0)
                    
                    # Final checkpoint save
                    await self._save_checkpoint(agent, checkpoint, task_id)
                    
                    yield {
                        "chunk": "",
                        "full_content": checkpoint.get_content(),
                        "token_count": checkpoint.token_count,
                        "chunk_count": checkpoint.chunk_count,
                        "progress": 1.0,
                        "done": True,
                        "duration_ms": chunk_data.get("duration_ms", 0),
                    }
                    
                    # Clean up active stream
                    if task_id in self.active_streams:
                        del self.active_streams[task_id]
                    
                    break
                
                if chunk_data.get("error"):
                    checkpoint.error = chunk_data["error"]
                    logger.error(f"Streaming error for task {task_id}: {checkpoint.error}")
                    
                    # Save checkpoint with error state
                    await self._save_checkpoint(agent, checkpoint, task_id)
                    
                    yield {
                        "chunk": "",
                        "full_content": checkpoint.get_content(),
                        "token_count": checkpoint.token_count,
                        "chunk_count": checkpoint.chunk_count,
                        "done": True,
                        "error": checkpoint.error,
                    }
                    
                    if task_id in self.active_streams:
                        del self.active_streams[task_id]
                    
                    break
                    
        except Exception as e:
            logger.exception(f"Streaming failed for task {task_id}: {e}")
            checkpoint.error = str(e)
            
            # Save checkpoint with error
            if task_id in self.active_streams:
                await self._save_checkpoint(agent, checkpoint, task_id)
                del self.active_streams[task_id]
            
            yield {
                "chunk": "",
                "full_content": checkpoint.get_content(),
                "token_count": checkpoint.token_count,
                "chunk_count": checkpoint.chunk_count,
                "done": True,
                "error": str(e),
            }
    
    async def _save_checkpoint(
        self,
        agent: Agent,
        checkpoint: StreamingCheckpoint,
        task_id: int,
    ):
        """Save checkpoint to agent's last_checkpoint JSON field."""
        checkpoint_data = checkpoint.save_checkpoint()
        
        # Load existing checkpoints
        existing = agent.last_checkpoint or {}
        if not isinstance(existing, dict):
            existing = {}
        
        # Save this task's checkpoint
        existing[f"task_{task_id}"] = checkpoint_data
        agent.last_checkpoint = existing
        
        # Commit to database
        try:
            await self.db.commit()
            logger.debug(f"Saved checkpoint for task {task_id} (tokens: {checkpoint.token_count})")
        except Exception as e:
            logger.error(f"Failed to save checkpoint for task {task_id}: {e}")
            # Don't fail the stream, just log the error
    
    async def stream_multi_chunk(
        self,
        task_id: int,
        agent: Agent,
        initial_prompt: str,
        max_chunks: int = 10,
        temperature: float | None = None,
    ) -> AsyncIterator[dict]:
        """
        Stream with automatic multi-chunk continuation for unlimited tokens.
        
        When LLM reaches max_tokens, automatically continues from where it left off.
        
        Args:
            task_id: Task identifier
            agent: Agent to query
            initial_prompt: Starting prompt
            max_chunks: Maximum number of chunks to generate
            temperature: Sampling temperature
        
        Yields:
            Streaming chunks with progress updates
        """
        checkpoint = StreamingCheckpoint(task_id, agent.id)
        self.active_streams[task_id] = checkpoint
        
        current_prompt = initial_prompt
        chunk_index = 0
        
        while chunk_index < max_chunks:
            logger.info(f"Generating chunk {chunk_index + 1}/{max_chunks} for task {task_id}")
            
            messages = [{"role": "user", "content": current_prompt}]
            
            # Stream this chunk
            chunk_complete = False
            chunk_content = ""
            
            try:
                async for chunk_data in chat_completion_stream(
                    agent=agent,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=4000,  # Generate 4k tokens per chunk
                ):
                    if chunk_data.get("content"):
                        content = chunk_data["content"]
                        chunk_content += content
                        checkpoint.add_chunk(content)
                        
                        yield {
                            "chunk": content,
                            "full_content": checkpoint.get_content(),
                            "token_count": checkpoint.token_count,
                            "chunk_count": checkpoint.chunk_count,
                            "current_chunk": chunk_index + 1,
                            "max_chunks": max_chunks,
                            "progress": (chunk_index + 1) / max_chunks,
                            "done": False,
                        }
                    
                    if chunk_data.get("done"):
                        chunk_complete = True
                        break
                    
                    if chunk_data.get("error"):
                        logger.error(f"Chunk {chunk_index} error: {chunk_data['error']}")
                        break
                
                # Save checkpoint after each chunk
                if chunk_content:
                    await self._save_checkpoint(agent, checkpoint, task_id)
                
                # Check if we should continue
                if not chunk_complete:
                    logger.warning(f"Chunk {chunk_index} incomplete, stopping")
                    break
                
                # Prepare continuation prompt
                current_prompt = (
                    f"Continue from where you left off. Maintain the same format and style. "
                    f"Previous content context:\n\n{checkpoint.get_content()[-2000:]}\n\n"
                    f"Continue:"
                )
                
                chunk_index += 1
                
                # Small delay between chunks to avoid rate limiting
                await asyncio.sleep(0.5)
                
            except Exception as e:
                logger.exception(f"Multi-chunk streaming failed: {e}")
                checkpoint.error = str(e)
                yield {
                    "chunk": "",
                    "full_content": checkpoint.get_content(),
                    "done": True,
                    "error": str(e),
                }
                break
        
        # Mark complete
        checkpoint.is_complete = True
        await self._save_checkpoint(agent, checkpoint, task_id)
        
        yield {
            "chunk": "",
            "full_content": checkpoint.get_content(),
            "token_count": checkpoint.token_count,
            "chunk_count": checkpoint.chunk_count,
            "total_chunks_generated": chunk_index,
            "progress": 1.0,
            "done": True,
        }
        
        if task_id in self.active_streams:
            del self.active_streams[task_id]
    
    def get_stream_status(self, task_id: int) -> dict | None:
        """Get current streaming status for a task."""
        if task_id not in self.active_streams:
            return None
        
        checkpoint = self.active_streams[task_id]
        return {
            "task_id": task_id,
            "agent_id": checkpoint.agent_id,
            "status": "streaming",
            "progress": checkpoint.get_progress(),
            "full_content": checkpoint.get_content(),
            "last_update": checkpoint.last_checkpoint_time.isoformat() if checkpoint.last_checkpoint_time else None,
        }
    
    async def cancel_stream(self, task_id: int) -> bool:
        """Cancel an active stream."""
        if task_id not in self.active_streams:
            return False
        
        checkpoint = self.active_streams[task_id]
        checkpoint.is_complete = True
        checkpoint.error = "Cancelled by user"
        
        # Save final checkpoint
        agent = await self.db.get(Agent, checkpoint.agent_id)
        if agent:
            await self._save_checkpoint(agent, checkpoint, task_id)
        
        del self.active_streams[task_id]
        logger.info(f"Cancelled stream for task {task_id}")
        return True


# Global instance for easy access
_streaming_manager: StreamingTaskManager | None = None


def get_streaming_manager(db_session: AsyncSession) -> StreamingTaskManager:
    """Get or create streaming manager instance."""
    global _streaming_manager
    if _streaming_manager is None:
        _streaming_manager = StreamingTaskManager(db_session)
    else:
        _streaming_manager.db = db_session
    return _streaming_manager
