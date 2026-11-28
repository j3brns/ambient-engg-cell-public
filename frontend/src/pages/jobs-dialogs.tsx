// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
import {
  Alert,
  Box,
  Button,
  Form,
  FormField,
  Input,
  Modal,
  Select,
  SpaceBetween,
  Textarea,
  Toggle,
} from "@cloudscape-design/components";
import { Job } from "../types/multi-agent";
import { JobsState } from "./use-jobs";
export default function JobDialogs({
  createTaskMutation,
  executeTaskMutation,
  clarificationConflict,
  executionError,
  handleCreateTask,
  handleRunExecution,
  agentOptions,
  taskTypeOptions,
  showCreateModal,
  setShowCreateModal,
  showExecuteModal,
  setShowExecuteModal,
  executingTask,
  formData,
  setFormData,
  humanResponse,
  setHumanResponse,
}: Pick<
  JobsState,
  | "createTaskMutation"
  | "executeTaskMutation"
  | "clarificationConflict"
  | "executionError"
  | "handleCreateTask"
  | "handleRunExecution"
  | "agentOptions"
  | "taskTypeOptions"
  | "showCreateModal"
  | "setShowCreateModal"
  | "showExecuteModal"
  | "setShowExecuteModal"
  | "executingTask"
  | "formData"
  | "setFormData"
  | "humanResponse"
  | "setHumanResponse"
>) {
  return (
    <>
      {/* Create Job Modal */}
      <Modal
        onDismiss={() => setShowCreateModal(false)}
        visible={showCreateModal}
        closeAriaLabel="Close modal"
        size="large"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setShowCreateModal(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                onClick={handleCreateTask}
                loading={createTaskMutation.isPending}
                disabled={
                  !formData.agentId || !formData.jobName || !formData.prompt
                }
              >
                Create Job
              </Button>
            </SpaceBetween>
          </Box>
        }
        header="Create New Job"
      >
        <Form>
          <SpaceBetween direction="vertical" size="l">
            {createTaskMutation.error && (
              <Alert type="error">
                Failed to create job: {createTaskMutation.error.message}
              </Alert>
            )}

            <FormField
              label="Job Name"
              description="A descriptive name for your job"
            >
              <Input
                value={formData.jobName}
                onChange={({ detail }) =>
                  setFormData({ ...formData, jobName: detail.value })
                }
                placeholder="Analyze quarterly report"
              />
            </FormField>

            <FormField
              label="Agent"
              description="Select which agent will execute this job"
            >
              <Select
                selectedOption={
                  agentOptions.find((opt) => opt.value === formData.agentId) ||
                  null
                }
                onChange={({ detail }) =>
                  setFormData({
                    ...formData,
                    agentId: detail.selectedOption.value || "",
                  })
                }
                options={agentOptions}
                placeholder="Choose an agent"
              />
            </FormField>

            <FormField
              label="Job Type"
              description="How this job should be executed"
            >
              <Select
                selectedOption={
                  taskTypeOptions.find(
                    (opt) => opt.value === formData.jobType
                  ) || null
                }
                onChange={({ detail }) =>
                  setFormData({
                    ...formData,
                    jobType: detail.selectedOption.value as Job["jobType"],
                  })
                }
                options={taskTypeOptions}
              />
            </FormField>

            <FormField
              label="Prompt"
              description="Detailed instructions for the agent"
            >
              <Textarea
                value={formData.prompt}
                onChange={({ detail }) =>
                  setFormData({ ...formData, prompt: detail.value })
                }
                placeholder="Please analyze the quarterly sales data and provide insights on..."
                rows={5}
              />
            </FormField>

            {formData.jobType === "scheduled" && (
              <FormField
                label="Schedule"
                description="Configure when this job should run"
              >
                <SpaceBetween direction="vertical" size="s">
                  <Toggle
                    checked={formData.schedule?.enabled || false}
                    onChange={({ detail }) =>
                      setFormData({
                        ...formData,
                        schedule: {
                          type: "recurring",
                          pattern: formData.schedule?.pattern || "daily",
                          enabled: detail.checked,
                        },
                      })
                    }
                  >
                    Enable scheduling
                  </Toggle>

                  {formData.schedule?.enabled && (
                    <Input
                      value={formData.schedule?.pattern || ""}
                      onChange={({ detail }) =>
                        setFormData({
                          ...formData,
                          schedule: {
                            ...formData.schedule!,
                            pattern: detail.value,
                          },
                        })
                      }
                      placeholder="daily at 9am, every 6 hours, weekly"
                    />
                  )}
                </SpaceBetween>
              </FormField>
            )}
          </SpaceBetween>
        </Form>
      </Modal>

      {/* Execute Job Modal */}
      <Modal
        onDismiss={() => setShowExecuteModal(false)}
        visible={showExecuteModal}
        closeAriaLabel="Close modal"
        footer={
          <Box float="right">
            <SpaceBetween direction="horizontal" size="xs">
              <Button variant="link" onClick={() => setShowExecuteModal(false)}>
                {clarificationConflict ? "Close" : "Cancel"}
              </Button>
              <Button
                variant="primary"
                onClick={handleRunExecution}
                disabled={
                  clarificationConflict ||
                  (executingTask?.requiresAction && !humanResponse.trim())
                }
                loading={executeTaskMutation.isPending}
              >
                {executingTask?.requiresAction
                  ? "Send Response"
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

          {executingTask?.requiresAction && (
            <FormField
              label="Your Response"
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
                    <Box variant="code">{executeTaskMutation.data.result}</Box>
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
    </>
  );
}
