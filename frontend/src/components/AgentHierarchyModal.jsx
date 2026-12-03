import { usePolling } from '../lib/api.js'
import { agentStatus, roleLabel, titleCase, toneFor } from '../lib/format.js'
import { Badge, EmptyState, Icon, LoadingBlock, Modal } from './UI.jsx'

export default function AgentHierarchyModal({ onClose }) {
  const hierarchy = usePolling('/agents/hierarchy', 30000)
  const roots = hierarchy.data || []

  return (
    <Modal open wide onClose={onClose} title="Team organization" description="Who reports to whom, and which agents are online right now.">
      {hierarchy.loading && !hierarchy.data && <LoadingBlock label="Loading organization…" />}
      {hierarchy.error && <div className="form-error">{hierarchy.error}</div>}
      {!hierarchy.loading && !hierarchy.error && roots.length === 0 && <EmptyState icon="hierarchy" title="No organization yet" description="Add teammates and choose who they report to." />}
      {roots.length > 0 && <div className="hierarchy-tree">{roots.map((node) => <HierarchyNode key={node.id} node={node} />)}</div>}
    </Modal>
  )
}

function HierarchyNode({ node, depth = 0 }) {
  const status = agentStatus(node)
  return (
    <div className="hierarchy-branch">
      <div className="hierarchy-node" style={{ '--depth': depth }}>
        <span className="hierarchy-icon"><Icon name={node.is_orchestrator ? 'spark' : 'team'} size={16} /></span>
        <div className="hierarchy-person">
          <strong>{node.name}</strong>
          <span>{roleLabel(node.role)}{node.is_orchestrator ? ' · Orchestrator' : ''}</span>
        </div>
        <Badge tone={toneFor(status)} dot>{titleCase(status)}</Badge>
      </div>
      {node.children?.length > 0 && (
        <div className="hierarchy-children">
          {node.children.map((child) => <HierarchyNode key={child.id} node={child} depth={depth + 1} />)}
        </div>
      )}
    </div>
  )
}
