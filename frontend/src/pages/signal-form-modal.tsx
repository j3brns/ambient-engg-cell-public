// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
import {
  Modal,
  Box,
  SpaceBetween,
  Button,
  Form,
  Alert,
  FormField,
  Input,
  Select,
  Textarea,
  Toggle,
} from "@cloudscape-design/components";
import type { useSignals } from "./use-signals";
type Props = Pick<
  ReturnType<typeof useSignals>,
  | "editingSignalId"
  | "setEditingSignalId"
  | "resetForm"
  | "setShowCreateModal"
  | "showCreateModal"
  | "handleUpdateSignal"
  | "handleCreateSignal"
  | "updateSignalMutation"
  | "createSignalMutation"
  | "formData"
  | "setFormData"
  | "agentOptions"
  | "signalUploadsBucket"
>;
export function SignalFormModal({
  editingSignalId,
  setEditingSignalId,
  resetForm,
  setShowCreateModal,
  showCreateModal,
  handleUpdateSignal,
  handleCreateSignal,
  updateSignalMutation,
  createSignalMutation,
  formData,
  setFormData,
  agentOptions,
  signalUploadsBucket,
}: Props) {
  return (
    <Modal
      onDismiss={() => {
        if (editingSignalId) {
          setEditingSignalId(null);
          resetForm();
        } else {
          setShowCreateModal(false);
        }
      }}
      visible={showCreateModal || editingSignalId !== null}
      closeAriaLabel="Close modal"
      size="large"
      footer={
        <Box float="right">
          <SpaceBetween direction="horizontal" size="xs">
            <Button
              variant="link"
              onClick={() => {
                if (editingSignalId) {
                  setEditingSignalId(null);
                  resetForm();
                } else {
                  setShowCreateModal(false);
                }
              }}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              onClick={
                editingSignalId ? handleUpdateSignal : handleCreateSignal
              }
              loading={
                editingSignalId
                  ? updateSignalMutation.isPending
                  : createSignalMutation.isPending
              }
              disabled={!formData.signalName || !formData.agentId}
            >
              {editingSignalId ? "Save Changes" : "Create Signal"}
            </Button>
          </SpaceBetween>
        </Box>
      }
      header={
        editingSignalId ? "Edit Ambient Signal" : "Create New Ambient Signal"
      }
    >
      <Form>
        <SpaceBetween direction="vertical" size="l">
          {createSignalMutation.error && !editingSignalId && (
            <Alert type="error">
              Failed to create signal: {createSignalMutation.error.message}
            </Alert>
          )}
          {updateSignalMutation.error && editingSignalId && (
            <Alert type="error">
              Failed to update signal: {updateSignalMutation.error.message}
            </Alert>
          )}

          <FormField
            label="Signal Name"
            description="A descriptive name for your ambient signal"
          >
            <Input
              value={formData.signalName}
              onChange={({ detail }) =>
                setFormData({ ...formData, signalName: detail.value })
              }
              placeholder="S3 Document Upload Monitor"
            />
          </FormField>

          <FormField
            label="Signal Type"
            description="Monitors S3 bucket for file uploads and triggers the selected agent"
          >
            <Input value="S3 File Upload" disabled readOnly />
          </FormField>

          <FormField
            label="Agent"
            description={
              editingSignalId
                ? "Agent assignment is fixed for a signal after creation; create a new signal to target a different agent."
                : "Select which agent will respond to this signal"
            }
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
              disabled={Boolean(editingSignalId)}
            />
          </FormField>

          <FormField
            label="Description"
            description="Describe what this signal monitors and how the agent should respond"
          >
            <Textarea
              value={formData.description}
              onChange={({ detail }) =>
                setFormData({ ...formData, description: detail.value })
              }
              placeholder="Monitor for new documents uploaded to S3 and have the agent summarize them..."
              rows={3}
            />
          </FormField>

          {formData.signalType === "s3_file_upload" && (
            <SpaceBetween direction="vertical" size="s">
              <FormField
                label="S3 Bucket Name"
                description="Signals may only watch the platform-managed uploads bucket. Upload sample files here to trigger this signal."
              >
                <Input
                  value={
                    formData.configuration.bucketName ||
                    signalUploadsBucket ||
                    ""
                  }
                  disabled
                  readOnly
                  onChange={({ detail }) =>
                    setFormData({
                      ...formData,
                      configuration: {
                        ...formData.configuration,
                        bucketName: detail.value,
                      },
                    })
                  }
                  placeholder="my-document-bucket"
                />
              </FormField>

              <FormField
                label="Prefix (Optional)"
                description="Only monitor files with this prefix (e.g., 'documents/' or 'uploads/2024/')"
              >
                <Input
                  value={formData.configuration.prefix || ""}
                  onChange={({ detail }) =>
                    setFormData({
                      ...formData,
                      configuration: {
                        ...formData.configuration,
                        prefix: detail.value,
                      },
                    })
                  }
                  placeholder="documents/"
                />
              </FormField>

              <FormField
                label="Suffix (Optional)"
                description="Only monitor files with this suffix (e.g., '.pdf', '.json', '.txt')"
              >
                <Input
                  value={formData.configuration.suffix || ""}
                  onChange={({ detail }) =>
                    setFormData({
                      ...formData,
                      configuration: {
                        ...formData.configuration,
                        suffix: detail.value,
                      },
                    })
                  }
                  placeholder=".pdf"
                />
              </FormField>
            </SpaceBetween>
          )}

          <FormField
            label="Enable Signal"
            description="Whether this signal should be active immediately"
          >
            <Toggle
              checked={formData.enabled}
              onChange={({ detail }) =>
                setFormData({ ...formData, enabled: detail.checked })
              }
            >
              Signal is {formData.enabled ? "enabled" : "disabled"}
            </Toggle>
          </FormField>

          <FormField
            label="Auto-execute when triggered"
            description={
              formData.autoExecute
                ? "The agent will run immediately after the signal fires - fully autonomous."
                : "The signal will create an inbox job that you review and run manually."
            }
          >
            <Toggle
              checked={formData.autoExecute}
              onChange={({ detail }) =>
                setFormData({
                  ...formData,
                  autoExecute: detail.checked,
                })
              }
            >
              Auto-execute is {formData.autoExecute ? "enabled" : "disabled"}
            </Toggle>
          </FormField>
        </SpaceBetween>
      </Form>
    </Modal>
  );
}
