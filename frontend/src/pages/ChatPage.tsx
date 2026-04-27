import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, ChatMessage, Citation } from "../api/client";

// ---- Citation pill ----

function CitationBadge({ citation, idx }: { citation: Citation; idx: number }) {
  const [open, setOpen] = useState(false);
  return (
    <span className="relative inline-block">
      <button
        onClick={() => setOpen((o) => !o)}
        className="ml-1 px-1.5 py-0.5 text-xs bg-indigo-100 text-indigo-700 rounded hover:bg-indigo-200 font-mono"
      >
        [{idx + 1}]
      </button>
      {open && (
        <div className="absolute z-10 bottom-full mb-1 left-0 w-72 bg-white border border-gray-200 rounded-lg shadow-lg p-3 text-xs text-gray-700">
          <div className="font-medium text-gray-900 mb-1 truncate">{citation.filename}</div>
          <div className="text-gray-500 mb-2">Score: {(citation.score * 100).toFixed(1)}%</div>
          <div className="italic text-gray-600 line-clamp-4">"{citation.snippet}"</div>
          <button
            onClick={() => setOpen(false)}
            className="absolute top-1.5 right-2 text-gray-400 hover:text-gray-600"
          >
            ✕
          </button>
        </div>
      )}
    </span>
  );
}

// ---- Message bubble ----

function MessageBubble({ msg }: { msg: ChatMessage }) {
  const isUser = msg.role === "user";
  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"} mb-4`}>
      <div
        className={`max-w-2xl rounded-2xl px-4 py-3 text-sm shadow-sm ${
          isUser
            ? "bg-indigo-600 text-white rounded-br-sm"
            : "bg-white border border-gray-200 text-gray-800 rounded-bl-sm"
        }`}
      >
        <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
        {!isUser && msg.citations && msg.citations.length > 0 && (
          <div className="mt-2 border-t border-gray-100 pt-2 flex flex-wrap gap-0.5 items-center">
            <span className="text-xs text-gray-400 mr-1">Sources:</span>
            {msg.citations.map((c, i) => (
              <CitationBadge key={c.chunk_id} citation={c} idx={i} />
            ))}
          </div>
        )}
        <p className={`text-xs mt-1 ${isUser ? "text-indigo-200" : "text-gray-400"}`}>
          {new Date(msg.created_at).toLocaleTimeString()}
        </p>
      </div>
    </div>
  );
}

// ---- Conversation sidebar ----

function ConversationList({
  activeId,
  onSelect,
  onNew,
}: {
  activeId: number | null;
  onSelect: (id: number) => void;
  onNew: () => void;
}) {
  const { data: convs = [] } = useQuery({
    queryKey: ["conversations"],
    queryFn: api.listConversations,
    refetchInterval: 15_000,
  });

  return (
    <aside className="w-56 flex-shrink-0 border-r border-gray-200 flex flex-col bg-white">
      <div className="p-3 border-b border-gray-100">
        <button
          onClick={onNew}
          className="w-full text-sm px-3 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700"
        >
          + New chat
        </button>
      </div>
      <div className="flex-1 overflow-y-auto">
        {convs.length === 0 && (
          <p className="text-xs text-gray-400 px-3 py-2">No conversations yet.</p>
        )}
        {convs.map((c) => (
          <button
            key={c.id}
            onClick={() => onSelect(c.id)}
            className={`w-full text-left px-3 py-2.5 text-sm border-b border-gray-50 hover:bg-gray-50 ${
              c.id === activeId ? "bg-indigo-50 text-indigo-700 font-medium" : "text-gray-700"
            }`}
          >
            <div className="truncate">{c.title || "Untitled"}</div>
            <div className="text-xs text-gray-400 truncate">
              {new Date(c.created_at).toLocaleDateString()}
            </div>
          </button>
        ))}
      </div>
    </aside>
  );
}

// ---- Input bar ----

function InputBar({
  onSend,
  loading,
}: {
  onSend: (text: string) => void;
  loading: boolean;
}) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  const submit = () => {
    const q = text.trim();
    if (!q || loading) return;
    onSend(q);
    setText("");
    ref.current?.focus();
  };

  const handleKey = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <div className="border-t border-gray-200 bg-white px-4 py-3">
      <div className="flex items-end gap-2 max-w-4xl mx-auto">
        <textarea
          ref={ref}
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKey}
          placeholder="Ask a question about your documents… (Enter to send)"
          className="flex-1 resize-none border border-gray-300 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent min-h-[44px] max-h-32 overflow-y-auto"
          style={{ height: "auto" }}
          disabled={loading}
        />
        <button
          onClick={submit}
          disabled={!text.trim() || loading}
          className="px-4 py-2.5 bg-indigo-600 text-white rounded-xl text-sm font-medium hover:bg-indigo-700 disabled:opacity-50 transition-colors"
        >
          {loading ? (
            <span className="flex items-center gap-1">
              <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24" fill="none">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
              </svg>
              Thinking
            </span>
          ) : (
            "Send"
          )}
        </button>
      </div>
      <p className="text-center text-xs text-gray-400 mt-1">
        Shift+Enter for new line
      </p>
    </div>
  );
}

// ---- Main Chat page ----

export default function ChatPage() {
  const qc = useQueryClient();
  const [activeConvId, setActiveConvId] = useState<number | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const { data: messages = [], isLoading: msgsLoading } = useQuery({
    queryKey: ["messages", activeConvId],
    queryFn: () => (activeConvId ? api.getMessages(activeConvId) : Promise.resolve([])),
    enabled: activeConvId !== null,
  });

  const chatMut = useMutation({
    mutationFn: (query: string) =>
      api.chat(query, activeConvId ?? undefined),
    onSuccess: (data) => {
      setActiveConvId(data.conversation_id);
      qc.invalidateQueries({ queryKey: ["messages", data.conversation_id] });
      qc.invalidateQueries({ queryKey: ["conversations"] });
    },
  });

  // Optimistic local message for immediate feedback
  const [pendingMsg, setPendingMsg] = useState<string | null>(null);

  const handleSend = (query: string) => {
    setPendingMsg(query);
    chatMut.mutate(query, {
      onSettled: () => setPendingMsg(null),
    });
  };

  // Auto-scroll to bottom
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, pendingMsg]);

  return (
    <div className="flex h-[calc(100vh-56px)]">
      <ConversationList
        activeId={activeConvId}
        onSelect={setActiveConvId}
        onNew={() => setActiveConvId(null)}
      />

      <div className="flex-1 flex flex-col bg-gray-50">
        {/* Message area */}
        <div className="flex-1 overflow-y-auto px-4 py-6">
          <div className="max-w-4xl mx-auto">
            {!activeConvId && messages.length === 0 && (
              <div className="text-center mt-24">
                <div className="text-4xl mb-4">💬</div>
                <h2 className="text-xl font-semibold text-gray-700 mb-2">
                  Ask your documents anything
                </h2>
                <p className="text-gray-500 text-sm max-w-md mx-auto">
                  Upload documents in the Admin panel, index them, then ask
                  questions here. Answers are grounded in your content with
                  source citations.
                </p>
              </div>
            )}

            {msgsLoading && (
              <p className="text-center text-sm text-gray-400">Loading messages…</p>
            )}

            {messages.map((msg) => (
              <MessageBubble key={msg.id} msg={msg} />
            ))}

            {/* Optimistic user message while waiting */}
            {pendingMsg && (
              <div className="flex justify-end mb-4">
                <div className="max-w-2xl bg-indigo-600 text-white rounded-2xl rounded-br-sm px-4 py-3 text-sm opacity-80">
                  {pendingMsg}
                </div>
              </div>
            )}

            {chatMut.isPending && !pendingMsg && (
              <div className="flex justify-start mb-4">
                <div className="bg-white border border-gray-200 rounded-2xl rounded-bl-sm px-4 py-3 text-sm text-gray-400 animate-pulse">
                  Thinking…
                </div>
              </div>
            )}

            {chatMut.isError && (
              <div className="text-center mb-4">
                <span className="text-xs text-red-500 bg-red-50 px-3 py-1.5 rounded-full border border-red-200">
                  {(chatMut.error as Error).message}
                </span>
              </div>
            )}

            <div ref={bottomRef} />
          </div>
        </div>

        <InputBar onSend={handleSend} loading={chatMut.isPending} />
      </div>
    </div>
  );
}
