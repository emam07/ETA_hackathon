import { useEffect, useRef, useState } from "react";
import { Send, Loader2, FileText, AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api, getDefaultProject, type Citation } from "@/lib/api";

interface Message {
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  error?: string;
  streaming?: boolean;
}

const SUGGESTIONS = [
  "What is the required UPS backup duration per spec?",
  "Are there any open RFIs related to UPS installation?",
  "What MTBF does the UPS specification require?",
  "Summarise the key action items from the procurement review.",
];

export function Copilot() {
  const [projectId, setProjectId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    getDefaultProject().then((p) => setProjectId(p?.id ?? null));
  }, []);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  async function ask(question: string) {
    if (!question.trim() || !projectId || busy) return;
    setInput("");
    setBusy(true);
    setMessages((m) => [
      ...m,
      { role: "user", content: question },
      { role: "assistant", content: "", streaming: true },
    ]);

    const patchLast = (patch: Partial<Message>) =>
      setMessages((m) => {
        const next = [...m];
        next[next.length - 1] = { ...next[next.length - 1], ...patch };
        return next;
      });

    try {
      await api.streamChat(projectId, question, (e) => {
        if (e.type === "citations") {
          patchLast({ citations: e.citations });
        } else if (e.type === "token") {
          setMessages((m) => {
            const next = [...m];
            const last = next[next.length - 1];
            next[next.length - 1] = { ...last, content: last.content + e.text };
            return next;
          });
        } else if (e.type === "error") {
          patchLast({ error: e.message });
        } else if (e.type === "done") {
          patchLast({ streaming: false });
        }
      });
    } catch (err) {
      patchLast({ error: String(err), streaming: false });
    } finally {
      patchLast({ streaming: false });
      setBusy(false);
    }
  }

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col">
      <header className="mb-4">
        <h1 className="text-2xl font-bold">AI Copilot</h1>
        <p className="text-muted-foreground">
          Ask any question about the project — answers are grounded in the indexed documents,
          with source citations.
        </p>
      </header>

      <div
        ref={scrollRef}
        className="flex-1 space-y-4 overflow-y-auto rounded-lg border border-border bg-card p-4"
      >
        {messages.length === 0 && (
          <div className="space-y-3 py-8 text-center">
            <p className="text-sm text-muted-foreground">Try one of these:</p>
            <div className="mx-auto flex max-w-xl flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => ask(s)}
                  disabled={!projectId || busy}
                  className="rounded-full border border-border px-3 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground disabled:opacity-50"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={i} className={msg.role === "user" ? "flex justify-end" : "flex justify-start"}>
            <div
              className={
                msg.role === "user"
                  ? "max-w-[80%] rounded-lg bg-primary px-4 py-2 text-sm text-primary-foreground"
                  : "max-w-[85%] space-y-2 rounded-lg bg-muted px-4 py-3 text-sm"
              }
            >
              {msg.role === "assistant" && msg.content && (
                <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
              )}
              {msg.role === "user" && <p className="whitespace-pre-wrap">{msg.content}</p>}

              {msg.streaming && !msg.content && !msg.error && (
                <span className="flex items-center gap-2 text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin" /> Searching documents…
                </span>
              )}

              {msg.error && (
                <div className="flex items-start gap-2 rounded-md border border-amber-500/40 bg-amber-500/10 p-2 text-xs text-amber-600 dark:text-amber-400">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{msg.error}</span>
                </div>
              )}

              {msg.citations && msg.citations.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {msg.citations.map((c) => (
                    <span
                      key={c.index}
                      title={`similarity ${c.similarity}`}
                      className="inline-flex items-center gap-1 rounded-full border border-border bg-background px-2 py-0.5 text-[11px] text-muted-foreground"
                    >
                      <FileText className="h-3 w-3" />
                      {c.label}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(input);
        }}
        className="mt-4 flex gap-2"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={projectId ? "Ask about the project…" : "Loading project…"}
          disabled={!projectId || busy}
          className="flex-1 rounded-md border border-border bg-background px-4 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
        />
        <Button type="submit" disabled={!projectId || busy || !input.trim()}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
          Ask
        </Button>
      </form>
    </div>
  );
}
