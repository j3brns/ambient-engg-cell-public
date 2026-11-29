// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
import { apiClient } from "../common/api-client/api-clients";
import { useState } from "react";
import {
  Alert,
  Badge,
  Box,
  Button,
  Container,
  FormField,
  Grid,
  Header,
  Modal,
  SpaceBetween,
  StatusIndicator,
  Tabs,
  Textarea,
} from "@cloudscape-design/components";
import BaseAppLayout from "../components/base-app-layout";
import ChatPanel from "../components/chat-panel";
import { InlineConversationHistory } from "../components/conversation-history";
import { Job } from "../types/multi-agent";
import { readClarificationSurface } from "./jobs-clarification-surface";
import JobDeliveryReceipt from "./job-delivery-receipt";
import {
  clarificationBlockedReason,
  jobStatusToChatStatus,
  jobTypeBadgeColor,
  jobTypeLabel,
} from "./jobs-format";
import { JobsState } from "./use-jobs";
export default function JobDetail({
  queryClient,
  handleBackToTasks,
  taskLogs,
  executeTaskMutation,
  clarificationBlocked,
  executionError,
  handleExecuteTask,
  handleRunExecution,
  getStatusColor,
  getAgentName,
  formatTimestamp,
  showExecuteModal,
  setShowExecuteModal,
  executingTask,
  taskDetailTabId,
  setTaskDetailTabId,
  humanResponse,
  setHumanResponse,
  specificTask,
}: Pick<
  JobsState,
  | "queryClient"
  | "handleBackToTasks"
  | "taskLogs"
  | "executeTaskMutation"
  | "clarificationBlocked"
  | "executionError"
  | "handleExecuteTask"
  | "handleRunExecution"
  | "getStatusColor"
  | "getAgentName"
  | "formatTimestamp"
  | "showExecuteModal"
  | "setShowExecuteModal"
  | "executingTask"
  | "taskDetailTabId"
  | "setTaskDetailTabId"
  | "humanResponse"
  | "setHumanResponse"
  | "specificTask"
> & { specificTask: Job }) {
  const [blockedChat, setBlockedChat] = useState<{
    jobId: string;
    reason: string;
  }>();
  const clarification =
    executingTask?.status === "interrupted" && executingTask.requiresAction
      ? readClarificationSurface(executingTask.clarificationSurface)
      : undefined;
  return (
    <BaseAppLayout
      content={
        <SpaceBetween size="l">
          <Header
            variant="h1"
            actions={
              <SpaceBetween direction="horizontal" size="xs">
                <Button iconName="arrow-left" onClick={handleBackToTasks}>
                  Back to Jobs
                </Button>
                {specificTask.requiresAction && (
                  <Button
                    variant="primary"
                    onClick={() => handleExecuteTask(specificTask)}
                  >
                    Provide Response
                  </Button>
                )}
                {(specificTask.status === "idle" ||
                  specificTask.status === "interrupted") && (
                  <Button
                    variant="normal"
                    onClick={() => handleExecuteTask(specificTask)}
                  >
                    Execute Job
                  </Button>
                )}
              </SpaceBetween>
            }
          >
            {specificTask.jobName}
          </Header>

          <Container>
            <Grid gridDefinition={[{ colspan: 8 }, { colspan: 4 }]}>
              <SpaceBetween direction="vertical" size="l">
                <div>
                  <Box variant="awsui-key-label">Job ID</Box>
                  <Box variant="code">{specificTask.jobId}</Box>
                </div>
                <div>
                  <Box variant="awsui-key-label">Agent</Box>
                  <Box>{getAgentName(specificTask.agentId)}</Box>
                </div>
                <div>
                  <Box variant="awsui-key-label">Session ID</Box>
                  <Box variant="code">{specificTask.sessionId}</Box>
                </div>
                <div>
                  <Box variant="awsui-key-label">Prompt</Box>
                  <Box variant="code">{specificTask.prompt}</Box>
                </div>
                {specificTask.finalResult && (
                  <div>
                    <Box variant="awsui-key-label">Final Result</Box>
                    <Box variant="code">{specificTask.finalResult}</Box>
                  </div>
                )}
                {specificTask.errorMessage && (
                  <div>
                    <Box variant="awsui-key-label">Error Message</Box>
                    <Box variant="code" color="text-status-error">
                      {specificTask.errorMessage}
                    </Box>
                  </div>
                )}
                {specificTask.schedule && (
                  <div>
                    <Box variant="awsui-key-label">Schedule</Box>
                    <SpaceBetween direction="vertical" size="xs">
                      <Box>Type: {specificTask.schedule.type}</Box>
                      <Box>Pattern: {specificTask.schedule.pattern}</Box>
                      <Box>
                        Enabled: {specificTask.schedule.enabled ? "Yes" : "No"}
                      </Box>
                      {specificTask.schedule.nextRun && (
                        <Box>
                          Next Run:{" "}
                          {formatTimestamp(specificTask.schedule.nextRun)}
                        </Box>
                      )}
                    </SpaceBetween>
                  </div>
                )}
              </SpaceBetween>
              <SpaceBetween direction="vertical" size="l">
                <div>
                  <Box variant="awsui-key-label">Status</Box>
                  <StatusIndicator type={getStatusColor(specificTask.status)}>
                    {specificTask.status.replace("_", " ")}
                  </StatusIndicator>
                </div>
                <div>
                  <Box variant="awsui-key-label">Type</Box>
                  <Badge color={jobTypeBadgeColor(specificTask.jobType)}>
                    {jobTypeLabel(specificTask.jobType)}
                  </Badge>
                </div>
                <div>
                  <Box variant="awsui-key-label">Requires Action</Box>
                  <StatusIndicator
                    type={specificTask.requiresAction ? "warning" : "success"}
                  >
                    {specificTask.requiresAction
                      ? "Yes - Human input needed"
                      : "No"}
                  </StatusIndicator>
                </div>
                <div>
                  <Box variant="awsui-key-label">Created</Box>
                  <Box>{formatTimestamp(specificTask.createdAt)}</Box>
                </div>
                <div>
                  <Box variant="awsui-key-label">Last Updated</Box>
                  <Box>{formatTimestamp(specificTask.updatedAt)}</Box>
                </div>
                {specificTask.nextRun && (
                  <div>
                    <Box variant="awsui-key-label">Next Scheduled Run</Box>
                    <Box>{formatTimestamp(specificTask.nextRun)}</Box>
                  </div>
                )}
              </SpaceBetween>
            </Grid>
          </Container>

          {/* Job Details Tabs */}
          <JobDeliveryReceipt receipt={specificTask.handoverDelivery} />
          <Container>
            <Tabs
              activeTabId={taskDetailTabId}
              onChange={({ detail }) => setTaskDetailTabId(detail.activeTabId)}
              tabs={[
                {
                  label: "Chat",
                  id: "conversation",
                  content: specificTask.sessionId ? (
                    <ChatPanel
                      key={specificTask.jobId}
                      sessionId={specificTask.sessionId}
                      status={jobStatusToChatStatus(specificTask)}
                      sendBlockedReason={
                        blockedChat?.jobId === specificTask.jobId
                          ? blockedChat.reason
                          : undefined
                      }
                      onSendMessage={async (message) => {
                        // Sending on a job-detail chat calls the existing
                        // execute endpoint. For an interrupted job we
                        // forward the message as `humanResponse` so the
                        // agent's continuation flow picks it up; for any
                        // other status (idle/completed) we start a fresh
                        // execution with the message as the new prompt via
                        // a conversation-store append + execute, matching
                        // the previous behaviour.
                        const expectedHandoverRevision =
                          specificTask.status === "interrupted"
                            ? specificTask.updatedAt
                            : undefined;
                        try {
                          await apiClient.multiAgentClient.executeTask(
                            specificTask.jobId,
                            {
                              humanResponse: message,
                              expectedHandoverRevision,
                            }
                          );
                        } catch (error) {
                          const reason =
                            expectedHandoverRevision && error instanceof Error
                              ? clarificationBlockedReason(error)
                              : undefined;
                          if (reason) {
                            setBlockedChat({
                              jobId: specificTask.jobId,
                              reason,
                            });
                            void queryClient.invalidateQueries({
                              queryKey: ["job", specificTask.jobId],
                              refetchType: "none",
                            });
                          }
                          throw error;
                        }
                        // Optimistically mark the job busy so the panel
                        // locks its composer; the polling effect above
                        // will refresh the real status.
                        queryClient.setQueryData(
                          ["job", specificTask.jobId],
                          (old: Job | undefined) =>
                            old
                              ? {
                                  ...old,
                                  status: "busy",
                                  requiresAction: false,
                                }
                              : old
                        );
                        queryClient.invalidateQueries({
                          queryKey: ["conversation", specificTask.sessionId],
                        });
                      }}
                      title="Chat"
                      allowHistoryDownload
                      subtitle={`Job: ${specificTask.jobName}`}
                      maxHeight="600px"
                    />
                  ) : (
                    <Box textAlign="center" color="inherit" padding="l">
                      <Box variant="p" color="inherit">
                        No conversation history available for this job.
                      </Box>
                    </Box>
                  ),
                },
                {
                  label: `Execution Logs ${taskLogs.length > 0 ? `(${taskLogs.length})` : ""}`,
                  id: "logs",
                  content: (
                    <div
                      id="job-logs-container"
                      style={{
                        maxHeight: "400px",
                        overflowY: "auto",
                        fontFamily: "monospace",
                        fontSize: "12px",
                        backgroundColor: "#232f3e",
                        color: "#ffffff",
                        padding: "12px",
                        borderRadius: "4px",
                      }}
                    >
                      {taskLogs.length === 0 ? (
                        <Box textAlign="center" color="inherit" padding="l">
                          <Box variant="p" color="inherit">
                            No execution logs available yet. Logs will appear
                            here when the job is executed.
                          </Box>
                        </Box>
                      ) : (
                        <SpaceBetween size="xs">
                          {taskLogs.map((log, index) => (
                            <div
                              key={index}
                              style={{
                                display: "flex",
                                alignItems: "flex-start",
                                gap: "8px",
                                padding: "4px 0",
                              }}
                            >
                              <span
                                style={{
                                  color: "#aab7b8",
                                  minWidth: "140px",
                                  flexShrink: 0,
                                }}
                              >
                                {new Date(log.timestamp).toLocaleTimeString()}
                              </span>
                              <span
                                style={{
                                  minWidth: "60px",
                                  flexShrink: 0,
                                  fontWeight: "bold",
                                  color:
                                    log.level === "error"
                                      ? "#ff5252"
                                      : log.level === "warning"
                                        ? "#ff9800"
                                        : log.level === "success"
                                          ? "#4caf50"
                                          : "#2196f3",
                                }}
                              >
                                [{log.level.toUpperCase()}]
                              </span>
                              <span style={{ flex: 1 }}>{log.message}</span>
                            </div>
                          ))}
                        </SpaceBetween>
                      )}
                    </div>
                  ),
                },
              ]}
            />
          </Container>

          {/* Execute Job Modal */}
          <Modal
            onDismiss={() => setShowExecuteModal(false)}
            visible={showExecuteModal}
            closeAriaLabel="Close modal"
            footer={
              <Box float="right">
                <SpaceBetween direction="horizontal" size="xs">
                  <Button
                    variant="link"
                    onClick={() => setShowExecuteModal(false)}
                  >
                    {clarificationBlocked ? "Close" : "Cancel"}
                  </Button>
                  <Button
                    variant="primary"
                    onClick={handleRunExecution}
                    disabled={
                      clarificationBlocked ||
                      (executingTask?.requiresAction && !humanResponse.trim())
                    }
                    loading={executeTaskMutation.isPending}
                  >
                    {executingTask?.requiresAction
                      ? (clarification?.submitLabel ?? "Send Response")
                      : "Execute Job"}
                  </Button>
                </SpaceBetween>
              </Box>
            }
            header={`${executingTask?.requiresAction ? "Respond to" : "Execute"} Job: ${executingTask?.jobName}`}
          >
            <SpaceBetween direction="vertical" size="l">
              {executingTask?.requiresAction && (
                <Alert type="info">
                  This job is waiting for human input to continue.
                </Alert>
              )}

              <div>
                <Box variant="awsui-key-label">Job Prompt</Box>
                <Box variant="code">{executingTask?.prompt}</Box>
              </div>

              {/* Show conversation history for interrupted jobs */}
              {executingTask?.requiresAction && executingTask?.sessionId && (
                <div>
                  <Box variant="awsui-key-label">Recent Conversation</Box>
                  <InlineConversationHistory
                    sessionId={executingTask.sessionId}
                    maxMessages={5}
                  />
                </div>
              )}

              {executingTask?.requiresAction && (
                <FormField
                  label={clarification?.fieldLabel ?? "Your Response"}
                  description="Provide the information the agent needs to continue"
                >
                  <Textarea
                    value={humanResponse}
                    onChange={({ detail }) => setHumanResponse(detail.value)}
                    placeholder="Enter your response here..."
                    rows={4}
                  />
                </FormField>
              )}

              {executeTaskMutation.data && (
                <Alert
                  type={
                    executeTaskMutation.data.status === "completed"
                      ? "success"
                      : executeTaskMutation.data.status === "interrupted"
                        ? "warning"
                        : "error"
                  }
                  header={`Job ${executeTaskMutation.data.status}`}
                >
                  <SpaceBetween direction="vertical" size="s">
                    {executeTaskMutation.data.result && (
                      <Box>
                        <strong>Result:</strong>
                        <Box variant="code">
                          {executeTaskMutation.data.result}
                        </Box>
                      </Box>
                    )}
                    {executeTaskMutation.data.requiresAction && (
                      <Box>
                        The job requires additional human input to continue.
                      </Box>
                    )}
                    {executeTaskMutation.data.error && (
                      <Box color="text-status-error">
                        <strong>Error:</strong> {executeTaskMutation.data.error}
                      </Box>
                    )}
                  </SpaceBetween>
                </Alert>
              )}

              {executionError && <Alert type="error">{executionError}</Alert>}
            </SpaceBetween>
          </Modal>
        </SpaceBetween>
      }
    />
  );
}
