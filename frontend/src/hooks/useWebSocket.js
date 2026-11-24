import { useState, useEffect, useRef, useCallback } from 'react';

export function useWebSocket(path) {
    const [messages, setMessages] = useState([]);
    const [isConnected, setIsConnected] = useState(false);
    const wsRef = useRef(null);
    const reconnectRef = useRef(null);
    const retryCountRef = useRef(0);

    useEffect(() => {
        if (!path) return undefined;
        let disposed = false;

        function scheduleReconnect() {
            if (disposed) return;

            const attempt = retryCountRef.current + 1;
            retryCountRef.current = attempt;

            const cappedAttempt = Math.min(attempt, 6);
            const baseDelay = Math.min(30000, 1000 * (2 ** cappedAttempt));
            const jitter = Math.floor(Math.random() * 350);
            const delay = baseDelay + jitter;

            if (reconnectRef.current) {
                clearTimeout(reconnectRef.current);
            }
            reconnectRef.current = setTimeout(() => {
                reconnectRef.current = null;
                connect();
            }, delay);
        }

        function connect() {
            if (disposed) return;

            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            const host = window.location.host;
            const url = `${protocol}//${host}${path}`;

            try {
                const ws = new WebSocket(url);
                wsRef.current = ws;

                ws.onopen = () => {
                    setIsConnected(true);
                    retryCountRef.current = 0;
                    if (reconnectRef.current) {
                        clearTimeout(reconnectRef.current);
                        reconnectRef.current = null;
                    }
                };

                ws.onmessage = (event) => {
                    try {
                        const data = JSON.parse(event.data);
                        setMessages(prev => {
                            const next = [...prev, data];
                            return next.length > 500 ? next.slice(-500) : next;
                        });
                    } catch {
                        setMessages(prev => {
                            const next = [...prev, { message: event.data, source: 'websocket' }];
                            return next.length > 500 ? next.slice(-500) : next;
                        });
                    }
                };

                ws.onclose = () => {
                    setIsConnected(false);
                    scheduleReconnect();
                };

                ws.onerror = () => {
                    if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
                        ws.close();
                    }
                };
            } catch {
                scheduleReconnect();
            }
        }

        connect();

        return () => {
            disposed = true;
            if (reconnectRef.current) {
                clearTimeout(reconnectRef.current);
                reconnectRef.current = null;
            }
            if (wsRef.current && (wsRef.current.readyState === WebSocket.OPEN || wsRef.current.readyState === WebSocket.CONNECTING)) {
                wsRef.current.close(1000, 'Client disconnect');
            }
            wsRef.current = null;
            setIsConnected(false);
        };
    }, [path]);

    const clearMessages = useCallback(() => setMessages([]), []);

    return { messages, isConnected, clearMessages };
}
