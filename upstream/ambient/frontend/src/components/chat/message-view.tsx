// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
/** Conversation bubbles, safe Markdown and empty/typing message states. */
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

export interface ConversationMessage {
  type: "human" | "ai";
  content: string;
  timestamp: string;
}

export function MessageBubble({
  message,
  agentLabel,
}: {
  message: ConversationMessage;
  agentLabel: string;
}) {
  const isHuman = message.type === "human";

  // Human turns: right-aligned blue bubble, no avatar or label.
  // Agent turns: left-aligned grey bubble with avatar + agent name.
  return (

    <div
      style={{
        display: "flex",
        justifyContent: isHuman ? "flex-end" : "flex-start",
        gap: "10px",
        alignItems: "flex-start",
      }}
    >
      {!isHuman && <AgentAvatar />}
      <div
        style={{
          maxWidth: "78%",
          display: "flex",
          flexDirection: "column",
          alignItems: isHuman ? "flex-end" : "flex-start",
        }}
      >

        {!isHuman && (
          <div
            style={{
              fontSize: "12px",
              color: "#5f6b7a",
              marginBottom: "4px",
              fontWeight: 600,
            }}
          >
            {agentLabel}
          </div>
        )}
        <div
          style={{
            backgroundColor: isHuman ? "#0972d3" : "#f2f3f5",
            color: isHuman ? "#ffffff" : "#1b1b1b",
            padding: "10px 14px",
            borderRadius: isHuman
              ? "14px 14px 4px 14px"
              : "14px 14px 14px 4px",
            fontSize: "15px",
            lineHeight: "1.55",
            wordBreak: "break-word",
          }}
          className={isHuman ? "chat-bubble-human" : "chat-bubble-agent"}

        >
          <MessageMarkdown content={message.content} inverted={isHuman} />
        </div>
      </div>
    </div>
  );
}


function MessageMarkdown({
  content,
  inverted,
}: {
  content: string;
  inverted: boolean;
}) {
  // react-markdown does not render raw HTML by default, so agent content
  // cannot inject arbitrary markup through this path.
  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: "8px",
      }}
    >

      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          p: ({ children }) => (
            <p style={{ margin: 0 }}>{children}</p>
          ),
          ul: ({ children }) => (
            <ul style={{ margin: "4px 0", paddingLeft: "20px" }}>
              {children}
            </ul>
          ),
          ol: ({ children }) => (
            <ol style={{ margin: "4px 0", paddingLeft: "20px" }}>
              {children}
            </ol>
          ),
          li: ({ children }) => (
            <li style={{ marginBottom: "2px" }}>{children}</li>
          ),
          code: ({ className, children, ...props }) => {
            const isBlock =
              /language-/.test(className || "") ||
              String(children).includes("\n");
            if (isBlock) {
              return (
                <pre
                  style={{
                    backgroundColor: inverted
                      ? "rgba(255, 255, 255, 0.15)"
                      : "#0f1419",
                    color: inverted ? "#ffffff" : "#e6e6e6",
                    padding: "10px 12px",
                    borderRadius: "8px",
                    overflowX: "auto",
                    fontSize: "13px",
                    lineHeight: "1.5",
                    margin: "4px 0",
                  }}
                >
                  <code {...props} className={className}>
                    {children}
                  </code>
                </pre>
              );
            }
            return (
              <code
                {...props}
                style={{
                  backgroundColor: inverted
                    ? "rgba(255, 255, 255, 0.18)"
                    : "rgba(15, 20, 25, 0.08)",
                  padding: "1px 6px",
                  borderRadius: "4px",
                  fontSize: "0.9em",
                  fontFamily:
                    "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, monospace",
                }}
              >
                {children}
              </code>
            );
          },
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              style={{
                color: inverted ? "#ffffff" : "#0972d3",
                textDecoration: "underline",
              }}
            >
              {children}
            </a>
          ),
          table: ({ children }) => (
            <div style={{ overflowX: "auto", margin: "4px 0" }}>
              <table
                style={{
                  borderCollapse: "collapse",
                  fontSize: "14px",
                }}
              >
                {children}
              </table>
            </div>
          ),
          th: ({ children }) => (
            <th
              style={{
                border: `1px solid ${inverted ? "rgba(255,255,255,0.3)" : "#d1d5db"}`,
                padding: "6px 10px",
                textAlign: "left",
                fontWeight: 600,
              }}
            >
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td
              style={{
                border: `1px solid ${inverted ? "rgba(255,255,255,0.3)" : "#d1d5db"}`,
                padding: "6px 10px",
              }}
            >
              {children}
            </td>
          ),
          strong: ({ children }) => (
            <strong style={{ fontWeight: 700 }}>{children}</strong>
          ),
          em: ({ children }) => <em style={{ fontStyle: "italic" }}>{children}</em>,
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}

function AgentAvatar() {
  return (

    <div
      aria-hidden="true"
      style={{
        width: "32px",
        height: "32px",
        minWidth: "32px",
        borderRadius: "50%",
        backgroundColor: "#0972d3",
        color: "#ffffff",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontSize: "14px",
        fontWeight: 600,
        flexShrink: 0,
      }}
    >
      AI
    </div>
  );
}


export function TypingIndicator({ agentLabel }: { agentLabel: string }) {
  return (

    <div
      style={{
        display: "flex",
        justifyContent: "flex-start",
        gap: "10px",
        alignItems: "flex-start",
      }}
    >
      <AgentAvatar />
      <div
        style={{
          backgroundColor: "#f2f3f5",
          padding: "14px 16px",
          borderRadius: "14px 14px 14px 4px",
          display: "flex",
          alignItems: "center",
          gap: "4px",
        }}
        aria-label={`${agentLabel} is typing`}
      >

        <Dot delay="0s" />
        <Dot delay="0.15s" />
        <Dot delay="0.3s" />
      </div>
    </div>
  );
}

function Dot({ delay }: { delay: string }) {
  // A single bouncing dot. The <style> element is rendered inline on each
  // Dot so the keyframes are available without a separate global stylesheet;
  // browsers dedupe identical <style> tags.
  return (
    <>
      <style>{dotsKeyframes}</style>

      <span
        style={{
          width: "7px",
          height: "7px",
          borderRadius: "50%",
          backgroundColor: "#5f6b7a",
          display: "inline-block",
          animation: "chatpanel-bounce 1.2s infinite ease-in-out",
          animationDelay: delay,
        }}
      />
    </>
  );
}

const dotsKeyframes = `
@keyframes chatpanel-bounce {
  0%, 80%, 100% { transform: translateY(0); opacity: 0.3; }
  40% { transform: translateY(-4px); opacity: 1; }
}
`;

export function EmptyState({ agentLabel }: { agentLabel: string }) {
  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        height: "100%",
        textAlign: "center",
        color: "#414d5c",
        padding: "32px 16px",
      }}
    >
      <div
        style={{
          width: "56px",
          height: "56px",
          borderRadius: "50%",
          backgroundColor: "#0972d3",
          color: "#ffffff",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontSize: "22px",
          fontWeight: 600,
          marginBottom: "16px",
        }}
      >
        AI
      </div>
      <div style={{ fontSize: "18px", fontWeight: 600, marginBottom: "6px" }}>
        Chat with {agentLabel}
      </div>
      <div style={{ fontSize: "14px", color: "#5f6b7a", maxWidth: "420px" }}>
        Ask a question or describe what you want help with. Your messages will
        appear here.
      </div>
    </div>
  );
}
