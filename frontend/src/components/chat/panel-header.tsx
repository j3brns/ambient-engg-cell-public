// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0

import type { ReactNode } from "react";
import { Button, Header, SpaceBetween } from "@cloudscape-design/components";
import type { ConversationMessage } from "./message-view";

interface ChatPanelHeaderProps {
  title: string;
  subtitle?: string;
  statusIndicator: ReactNode;
  allowHistoryDownload: boolean;
  downloadableHistory?: ConversationMessage[];
}

export default function ChatPanelHeader({
  title,
  subtitle,
  statusIndicator,
  allowHistoryDownload,
  downloadableHistory,
}: ChatPanelHeaderProps) {
  const downloadHistory = () => {
    if (!downloadableHistory) return;
    const history = downloadableHistory.map(({ type, content, timestamp }) => ({
      type,
      content,
      timestamp,
    }));
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(history, null, 2) + "\n"], {
        type: "application/json",
      })
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "job-conversation.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  };

  return (
    <div
      style={{
        padding: "12px 16px",
        borderBottom: "1px solid #e9ebed",
        backgroundColor: "#fafbfc",
      }}
    >
      <Header
        variant="h3"
        description={subtitle}
        actions={
          allowHistoryDownload ? (
            <SpaceBetween direction="horizontal" size="s">
              <Button disabled={!downloadableHistory} onClick={downloadHistory}>
                Download history
              </Button>
              {statusIndicator}
            </SpaceBetween>
          ) : (
            statusIndicator
          )
        }
      >
        {title}
      </Header>
    </div>
  );
}
