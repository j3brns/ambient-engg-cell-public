// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
import JobDialogs from "./jobs-dialogs";
import {
  Badge,
  Box,
  Button,
  Container,
  Header,
  Link,
  Pagination,
  SpaceBetween,
  StatusIndicator,
  Table,
  Tabs,
  TextFilter,
} from "@cloudscape-design/components";
import BaseAppLayout from "../components/base-app-layout";
import { Job } from "../types/multi-agent";
import { jobTypeBadgeColor, jobTypeLabel } from "./jobs-format";
import { JobsState } from "./use-jobs";
export default function JobsList({
  pageSize,
  handleViewTask,
  createTaskMutation,
  executeTaskMutation,
  clarificationConflict,
  executionError,
  deleteTaskMutation,
  handleCreateTask,
  handleExecuteTask,
  handleRunExecution,
  handleDeleteSelected,
  getStatusColor,
  getAgentName,
  formatTimestamp,
  agentOptions,
  taskTypeOptions,
  filteredTasks,
  tabCounts,
  selectedItems,
  setSelectedItems,
  showCreateModal,
  setShowCreateModal,
  showExecuteModal,
  setShowExecuteModal,
  executingTask,
  filteringText,
  setFilteringText,
  currentPageIndex,
  setCurrentPageIndex,
  activeTabId,
  setActiveTabId,
  recentlyViewedTasks,
  formData,
  setFormData,
  humanResponse,
  setHumanResponse,
  tasksData,
}: Pick<
  JobsState,
  | "pageSize"
  | "handleViewTask"
  | "createTaskMutation"
  | "executeTaskMutation"
  | "clarificationConflict"
  | "executionError"
  | "deleteTaskMutation"
  | "handleCreateTask"
  | "handleExecuteTask"
  | "handleRunExecution"
  | "handleDeleteSelected"
  | "getStatusColor"
  | "getAgentName"
  | "formatTimestamp"
  | "agentOptions"
  | "taskTypeOptions"
  | "filteredTasks"
  | "tabCounts"
  | "selectedItems"
  | "setSelectedItems"
  | "showCreateModal"
  | "setShowCreateModal"
  | "showExecuteModal"
  | "setShowExecuteModal"
  | "executingTask"
  | "filteringText"
  | "setFilteringText"
  | "currentPageIndex"
  | "setCurrentPageIndex"
  | "activeTabId"
  | "setActiveTabId"
  | "recentlyViewedTasks"
  | "formData"
  | "setFormData"
  | "humanResponse"
  | "setHumanResponse"
  | "tasksData"
>) {
  return (
    <BaseAppLayout
      content={
        <SpaceBetween size="l">
          <Header
            variant="h1"
            description="Create and manage jobs for your agents"
            actions={
              <Button
                variant="primary"
                onClick={() => setShowCreateModal(true)}
              >
                Create New Job
              </Button>
            }
          >
            Job Management
          </Header>

          <Container>
            <Tabs
              activeTabId={activeTabId}
              onChange={({ detail }) => setActiveTabId(detail.activeTabId)}
              tabs={[
                {
                  label: `All (${tabCounts.all})`,
                  id: "all",
                  content: null,
                },
                {
                  label: `Idle (${tabCounts.idle})`,
                  id: "idle",
                  content: null,
                },
                {
                  label: `Running (${tabCounts.busy})`,
                  id: "busy",
                  content: null,
                },
                {
                  label: `Completed (${tabCounts.completed})`,
                  id: "completed",
                  content: null,
                },
                {
                  label: `Interrupted (${tabCounts.interrupted})`,
                  id: "interrupted",
                  content: null,
                },
                {
                  label: `Error (${tabCounts.error})`,
                  id: "error",
                  content: null,
                },
              ]}
            />

            <Table
              resizableColumns
              columnDefinitions={[
                {
                  id: "name",
                  header: "Job Name",
                  cell: (job: Job) => (
                    <Link onFollow={() => handleViewTask(job)}>
                      {job.jobName}
                    </Link>
                  ),
                  sortingField: "jobName",
                },
                {
                  id: "agent",
                  header: "Agent",
                  cell: (job: Job) => getAgentName(job.agentId),
                },
                {
                  id: "type",
                  header: "Type",
                  cell: (job: Job) => (
                    <Badge color={jobTypeBadgeColor(job.jobType)}>
                      {jobTypeLabel(job.jobType)}
                    </Badge>
                  ),
                },

                {
                  id: "status",
                  header: "Status",
                  cell: (job: Job) => (
                    <StatusIndicator type={getStatusColor(job.status)}>
                      {job.status.replace("_", " ")}
                    </StatusIndicator>
                  ),
                },
                {
                  id: "prompt",
                  header: "Prompt",
                  cell: (job: Job) => (
                    <Box fontSize="body-s">
                      {job.prompt.length > 50
                        ? `${job.prompt.substring(0, 50)}...`
                        : job.prompt}
                    </Box>
                  ),
                },
                {
                  id: "updated",
                  header: "Last Updated",
                  cell: (job: Job) => formatTimestamp(job.updatedAt),
                  sortingField: "updatedAt",
                },
                {
                  id: "actions",
                  header: "Actions",
                  cell: (job: Job) => (
                    <SpaceBetween direction="horizontal" size="xs">
                      {job.requiresAction && (
                        <Button
                          variant="primary"
                          onClick={() => handleExecuteTask(job)}
                        >
                          Respond
                        </Button>
                      )}
                      {(job.status === "idle" ||
                        job.status === "interrupted") && (
                        <Button
                          variant="normal"
                          onClick={() => handleExecuteTask(job)}
                        >
                          Execute
                        </Button>
                      )}
                    </SpaceBetween>
                  ),
                  minWidth: 140,
                },
              ]}
              items={filteredTasks}
              loadingText="Loading jobs"
              selectedItems={selectedItems}
              onSelectionChange={({ detail }) =>
                setSelectedItems(detail.selectedItems)
              }
              selectionType="multi"
              trackBy="jobId"
              empty={
                <Box textAlign="center" color="inherit">
                  <b>No jobs found</b>
                  <Box variant="p" color="inherit">
                    Create your first job to get started.
                  </Box>
                </Box>
              }
              filter={
                <TextFilter
                  filteringText={filteringText}
                  onChange={({ detail }) =>
                    setFilteringText(detail.filteringText)
                  }
                  filteringPlaceholder="Find jobs"
                />
              }
              header={
                <Header
                  counter={`(${filteredTasks.length})`}
                  actions={
                    <SpaceBetween direction="horizontal" size="xs">
                      <Button
                        disabled={selectedItems.length === 0}
                        onClick={handleDeleteSelected}
                        loading={deleteTaskMutation.isPending}
                      >
                        Delete Selected
                      </Button>
                    </SpaceBetween>
                  }
                >
                  Jobs
                </Header>
              }
              pagination={
                <Pagination
                  currentPageIndex={currentPageIndex}
                  onChange={({ detail }) =>
                    setCurrentPageIndex(detail.currentPageIndex)
                  }
                  pagesCount={Math.ceil((tasksData?.total || 0) / pageSize)}
                />
              }
            />
          </Container>

          {/* Recently Viewed Jobs */}
          {recentlyViewedTasks.length > 0 && (
            <Container header={<Header variant="h2">Recently Viewed</Header>}>
              <Table
                resizableColumns
                columnDefinitions={[
                  {
                    id: "name",
                    header: "Job Name",
                    cell: (job: Job) => (
                      <Link onFollow={() => handleViewTask(job)}>
                        {job.jobName}
                      </Link>
                    ),
                  },
                  {
                    id: "agent",
                    header: "Agent",
                    cell: (job: Job) => getAgentName(job.agentId),
                  },
                  {
                    id: "status",
                    header: "Status",
                    cell: (job: Job) => (
                      <StatusIndicator type={getStatusColor(job.status)}>
                        {job.status.replace("_", " ")}
                      </StatusIndicator>
                    ),
                  },
                  {
                    id: "updated",
                    header: "Last Updated",
                    cell: (job: Job) => formatTimestamp(job.updatedAt),
                  },
                  {
                    id: "actions",
                    header: "Actions",
                    cell: (job: Job) => (
                      <SpaceBetween direction="horizontal" size="xs">
                        {job.requiresAction && (
                          <Button
                            variant="primary"
                            onClick={() => handleExecuteTask(job)}
                          >
                            Respond
                          </Button>
                        )}
                        {(job.status === "idle" ||
                          job.status === "interrupted") && (
                          <Button
                            variant="normal"
                            onClick={() => handleExecuteTask(job)}
                          >
                            Execute
                          </Button>
                        )}
                      </SpaceBetween>
                    ),
                    minWidth: 140,
                  },
                ]}
                items={recentlyViewedTasks}
                trackBy="jobId"
                empty={
                  <Box textAlign="center" color="inherit">
                    No recently viewed jobs
                  </Box>
                }
                variant="borderless"
              />
            </Container>
          )}

          <JobDialogs
            createTaskMutation={createTaskMutation}
            executeTaskMutation={executeTaskMutation}
            clarificationConflict={clarificationConflict}
            executionError={executionError}
            handleCreateTask={handleCreateTask}
            handleRunExecution={handleRunExecution}
            agentOptions={agentOptions}
            taskTypeOptions={taskTypeOptions}
            showCreateModal={showCreateModal}
            setShowCreateModal={setShowCreateModal}
            showExecuteModal={showExecuteModal}
            setShowExecuteModal={setShowExecuteModal}
            executingTask={executingTask}
            formData={formData}
            setFormData={setFormData}
            humanResponse={humanResponse}
            setHumanResponse={setHumanResponse}
          />
        </SpaceBetween>
      }
    />
  );
}
