import { useEffect, useRef, useState } from "react";
import { apiBase } from "../api/client";

interface Props {
  deploymentId: number;
  onEnd?: () => void;
}

export function DeployLog({ deploymentId, onEnd }: Props) {
  const [lines, setLines] = useState<string[]>([]);
  const [ended, setEnded] = useState(false);
  const boxRef = useRef<HTMLPreElement | null>(null);

  useEffect(() => {
    setLines([]);
    setEnded(false);
    const source = new EventSource(
      `${apiBase()}/api/deployments/${deploymentId}/logs`,
      { withCredentials: true },
    );

    source.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        if (payload.type === "log") {
          setLines((prev) => [...prev, payload.line as string]);
        } else if (payload.type === "end") {
          setEnded(true);
          source.close();
          onEnd?.();
        }
      } catch {
        // ignore malformed event
      }
    };

    source.onerror = () => {
      setEnded(true);
      source.close();
      onEnd?.();
    };

    return () => source.close();
  }, [deploymentId, onEnd]);

  useEffect(() => {
    if (boxRef.current) {
      boxRef.current.scrollTop = boxRef.current.scrollHeight;
    }
  }, [lines]);

  return (
    <pre
      ref={boxRef}
      className="h-96 overflow-auto rounded-lg border border-panel-700 bg-panel-950 p-4 font-mono text-xs leading-relaxed text-panel-300"
    >
      {lines.length === 0 ? (
        <span className="text-panel-600">Ожидание логов...</span>
      ) : (
        lines.join("\n")
      )}
      {ended && "\n\n[завершено]"}
    </pre>
  );
}
