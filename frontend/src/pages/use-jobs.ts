// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
import { useState, useEffect, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { apiClient } from "../common/api-client/api-clients";
import { QUERY_CONFIG } from "../common/constants";
import {
  Job,
  ListTasksResponse,
  CreateTaskRequest,
  TaskFormData,
  Agent,
  ExecuteTaskRequest,
} from "../types/multi-agent";
export function useJobs() {
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedItems, setSelectedItems] = useState<Job[]>([]);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showExecuteModal, setShowExecuteModal] = useState(false);
  const [executingTask, setExecutingTask] = useState<Job | null>(null);
  const [filteringText, setFilteringText] = useState("");
  const [currentPageIndex, setCurrentPageIndex] = useState(1);
  const [activeTabId, setActiveTabId] = useState("all");
  const [recentlyViewedTasks, setRecentlyViewedTasks] = useState<Job[]>([]);
  const [taskDetailTabId, setTaskDetailTabId] = useState("conversation");
  const pageSize = 10;
  const taskIdFromUrl = searchParams.get("jobId");
  const [formData, setFormData] = useState<TaskFormData>({
    agentId: "",
    jobName: "",
    jobType: "user_initiated",
    prompt: "",
    schedule: undefined,
  });
  const [humanResponse, setHumanResponse] = useState("");
  const handleViewTask = (job: Job) => {
    setRecentlyViewedTasks((prev) => {
      const filtered = prev.filter((t) => t.jobId !== job.jobId);
      return [job, ...filtered].slice(0, 5);
    });
    setSearchParams({ jobId: job.jobId });
  };
  const handleBackToTasks = () => {
    setSearchParams({});
  };
  const { data: tasksData } = useQuery({
    queryKey: ["jobs", activeTabId, filteringText, currentPageIndex],
    queryFn: () => {
      let statusFilter = activeTabId === "all" ? undefined : activeTabId;
      if (activeTabId === "busy") {
        statusFilter = undefined;
      }
      console.log(
        "Fetching jobs with status filter:",
        statusFilter,
        "for tab:",
        activeTabId
      );
      return apiClient.multiAgentClient.listTasks({
        status: statusFilter,
        page: currentPageIndex,
        pageSize: pageSize,
      });
    },
    staleTime: 5 * 60 * 1000, // 5 minutes - data is fresh for 5 minutes
    refetchOnWindowFocus: false, // Don't refetch on window focus
    refetchInterval: false, // Disable all polling - rely on invalidation only
  });
  const { data: allTasksData } = useQuery({
    queryKey: ["all-jobs-for-counts"],
    queryFn: () => apiClient.multiAgentClient.listTasks({ pageSize: 1000 }),
    staleTime: 5 * 60 * 1000, // 5 minutes - data is fresh for 5 minutes
    refetchOnWindowFocus: false, // Don't refetch on window focus
    refetchInterval: false, // Disable all polling - rely on invalidation only
  });
  const { data: agentsData } = useQuery({
    queryKey: ["agents-for-jobs"],
    queryFn: () => apiClient.multiAgentClient.listAgents({ pageSize: 100 }),
  });
  const { data: specificTask } = useQuery({
    queryKey: ["job", taskIdFromUrl],
    queryFn: () =>
      taskIdFromUrl ? apiClient.multiAgentClient.getTask(taskIdFromUrl) : null,
    enabled: !!taskIdFromUrl,
  });
  const taskLogs = useMemo(
    () => specificTask?.executionLogs ?? [],
    [specificTask?.executionLogs]
  );
  useEffect(() => {
    if (taskLogs.length > 0 && taskDetailTabId === "logs") {
      const logsContainer = document.getElementById("job-logs-container");
      if (logsContainer) {
        logsContainer.scrollTop = logsContainer.scrollHeight;
      }
    }
  }, [taskLogs, taskDetailTabId]);
  useEffect(() => {
    if (!taskIdFromUrl) return;
    const terminalStatuses = ["completed", "error", "idle"];
    if (
      specificTask &&
      !specificTask.requiresAction &&
      terminalStatuses.includes(specificTask.status)
    ) {
      return;
    }
    const interval = setInterval(() => {
      queryClient.invalidateQueries({ queryKey: ["job", taskIdFromUrl] });
    }, 2000); // Poll every 2 seconds
    return () => clearInterval(interval);
  }, [taskIdFromUrl, queryClient, specificTask]);
  const createTaskMutation = useMutation({
    mutationFn: (taskData: CreateTaskRequest) =>
      apiClient.multiAgentClient.createTask(taskData),
    onSuccess: (newTask) => {
      queryClient.setQueryData(
        ["jobs", activeTabId, filteringText, currentPageIndex],
        (old: ListTasksResponse | undefined) => {
          if (!old) return old;
          return {
            ...old,
            jobs: [newTask, ...old.jobs],
            total: old.total + 1,
          };
        }
      );
      queryClient.setQueryData(
        ["all-jobs-for-counts"],
        (old: ListTasksResponse | undefined) => {
          if (!old) return old;
          return {
            ...old,
            jobs: [newTask, ...old.jobs],
            total: old.total + 1,
          };
        }
      );
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      queryClient.invalidateQueries({ queryKey: ["all-jobs-for-counts"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["recent-jobs"] });
      setShowCreateModal(false);
      resetForm();
    },
  });
  const executeTaskMutation = useMutation({
    retry: (failureCount, error) =>
      !("status" in error && error.status === 409) &&
      failureCount < QUERY_CONFIG.RETRY.MUTATIONS,
    mutationFn: ({
      jobId,
      ...request
    }: ExecuteTaskRequest & { jobId: string }) => {
      return apiClient.multiAgentClient.executeTask(jobId, request);
    },
    onMutate: async ({ jobId, expectedHandoverRevision }) => {
      if (!expectedHandoverRevision) {
        setShowExecuteModal(false);
        setHumanResponse("");
        setExecutingTask(null);
      }
      await queryClient.cancelQueries({ queryKey: ["jobs"] });
      await queryClient.cancelQueries({ queryKey: ["all-jobs-for-counts"] });
      if (taskIdFromUrl) {
        await queryClient.cancelQueries({ queryKey: ["job", taskIdFromUrl] });
      }
      const previousTasks = queryClient.getQueryData([
        "jobs",
        activeTabId,
        filteringText,
        currentPageIndex,
      ]);
      const previousAllTasks = queryClient.getQueryData([
        "all-jobs-for-counts",
      ]);
      const previousSpecificTask = taskIdFromUrl
        ? queryClient.getQueryData(["job", taskIdFromUrl])
        : null;
      const updateTask = (job: Job): Job =>
        job.jobId === jobId
          ? {
              ...job,
              status: "busy",
              requiresAction: false,
              updatedAt: new Date().toISOString(),
            }
          : job;
      queryClient.setQueryData(
        ["jobs", activeTabId, filteringText, currentPageIndex],
        (old: ListTasksResponse | undefined) => {
          if (!old) return old;
          return {
            ...old,
            jobs: old.jobs.map(updateTask),
          };
        }
      );
      queryClient.setQueryData(
        ["all-jobs-for-counts"],
        (old: ListTasksResponse | undefined) => {
          if (!old) return old;
          return {
            ...old,
            jobs: old.jobs.map(updateTask),
          };
        }
      );
      if (taskIdFromUrl && taskIdFromUrl === jobId) {
        queryClient.setQueryData(
          ["job", taskIdFromUrl],
          (old: Job | undefined) => {
            if (!old) return old;
            return {
              ...old,
              status: "busy",
              requiresAction: false,
              updatedAt: new Date().toISOString(),
            };
          }
        );
      }
      return { previousTasks, previousAllTasks, previousSpecificTask };
    },
    onSuccess: (_, variables) => {
      if (variables.expectedHandoverRevision) {
        setShowExecuteModal(false);
        setHumanResponse("");
        setExecutingTask(null);
      }
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      queryClient.invalidateQueries({ queryKey: ["all-jobs-for-counts"] });
      if (taskIdFromUrl) {
        queryClient.invalidateQueries({ queryKey: ["job", taskIdFromUrl] });
      }
      const job =
        selectedItems.find((t) => t.jobId === variables.jobId) || specificTask;
      if (job?.sessionId) {
        queryClient.invalidateQueries({
          queryKey: ["conversation", job.sessionId],
        });
        queryClient.invalidateQueries({
          queryKey: ["conversation-context", job.sessionId],
        });
      }
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["recent-jobs"] });
    },
    onError: (error, variables, context) => {
      if (context?.previousTasks) {
        queryClient.setQueryData(
          ["jobs", activeTabId, filteringText, currentPageIndex],
          context.previousTasks
        );
      }
      if (context?.previousAllTasks) {
        queryClient.setQueryData(
          ["all-jobs-for-counts"],
          context.previousAllTasks
        );
      }
      if (context?.previousSpecificTask && taskIdFromUrl) {
        queryClient.setQueryData(
          ["job", taskIdFromUrl],
          context.previousSpecificTask
        );
      }
      if (!variables.expectedHandoverRevision) {
        setShowExecuteModal(true);
        setExecutingTask(
          selectedItems.find((t) => t.jobId === variables.jobId) || null
        );
      } else if ("status" in error && error.status === 409) {
        queryClient.invalidateQueries({ queryKey: ["jobs"] });
        queryClient.invalidateQueries({ queryKey: ["all-jobs-for-counts"] });
        queryClient.invalidateQueries({ queryKey: ["job", variables.jobId] });
      }
      console.error("Job execution failed:", error);
    },
  });
  const clarificationConflict =
    !!executeTaskMutation.variables?.expectedHandoverRevision &&
    executeTaskMutation.error !== null &&
    "status" in executeTaskMutation.error &&
    executeTaskMutation.error.status === 409;
  const executionError = clarificationConflict
    ? "This clarification is no longer pending. Copy your draft before closing, then review the latest job."
    : executeTaskMutation.error &&
      `Execution failed: ${executeTaskMutation.error.message}`;
  const deleteTaskMutation = useMutation({
    mutationFn: (jobId: string) => apiClient.multiAgentClient.deleteTask(jobId),
    onSuccess: (_, deletedTaskId) => {
      queryClient.setQueryData(
        ["jobs", activeTabId, filteringText, currentPageIndex],
        (old: ListTasksResponse | undefined) => {
          if (!old) return old;
          return {
            ...old,
            jobs: old.jobs.filter((job: Job) => job.jobId !== deletedTaskId),
            total: old.total - 1,
          };
        }
      );
      queryClient.setQueryData(
        ["all-jobs-for-counts"],
        (old: ListTasksResponse | undefined) => {
          if (!old) return old;
          return {
            ...old,
            jobs: old.jobs.filter((job: Job) => job.jobId !== deletedTaskId),
            total: old.total - 1,
          };
        }
      );
      setRecentlyViewedTasks((prev) =>
        prev.filter((job) => job.jobId !== deletedTaskId)
      );
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      queryClient.invalidateQueries({ queryKey: ["all-jobs-for-counts"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["recent-jobs"] });
      setSelectedItems([]);
    },
  });
  const resetForm = () => {
    setFormData({
      agentId: "",
      jobName: "",
      jobType: "user_initiated",
      prompt: "",
      schedule: undefined,
    });
  };
  const handleCreateTask = () => {
    createTaskMutation.mutate({
      agentId: formData.agentId,
      jobName: formData.jobName,
      jobType: formData.jobType,
      prompt: formData.prompt,
      schedule: formData.schedule,
    });
  };
  const handleExecuteTask = (job: Job) => {
    setHumanResponse("");
    setExecutingTask(job);
    executeTaskMutation.reset();
    setShowExecuteModal(true);
  };
  const handleRunExecution = () => {
    if (executingTask) {
      if (
        clarificationConflict ||
        (executingTask.requiresAction && !humanResponse.trim())
      )
        return;
      executeTaskMutation.mutate({
        jobId: executingTask.jobId,
        humanResponse: humanResponse || undefined,
        expectedHandoverRevision: executingTask.requiresAction
          ? executingTask.updatedAt
          : undefined,
      });
    }
  };
  const handleDeleteSelected = () => {
    selectedItems.forEach((job) => {
      deleteTaskMutation.mutate(job.jobId);
    });
  };
  const getStatusColor = (status: string) => {
    switch (status) {
      case "completed":
        return "success";
      case "busy":
      case "scheduled_for_execution":
        return "in-progress";
      case "interrupted":
        return "warning";
      case "error":
        return "error";
      default:
        return "stopped";
    }
  };
  const getAgentName = (agentId: string) => {
    return (
      agentsData?.agents.find((a: Agent) => a.agentId === agentId)?.agentName ||
      "Unknown Agent"
    );
  };
  const formatTimestamp = (timestamp: string) => {
    return new Date(timestamp).toLocaleString();
  };
  const agentOptions =
    agentsData?.agents.map((agent) => ({
      label: agent.agentName,
      value: agent.agentId,
    })) || [];
  const taskTypeOptions = [
    { label: "User Initiated", value: "user_initiated" },
    { label: "Scheduled", value: "scheduled" },
  ];
  const filteredTasks =
    tasksData?.jobs.filter((job) => {
      if (activeTabId !== "all") {
        if (activeTabId === "busy") {
          if (
            !(job.status === "busy" || job.status === "scheduled_for_execution")
          ) {
            return false;
          }
        } else {
          if (job.status !== activeTabId) {
            return false;
          }
        }
      }
      if (filteringText) {
        return (
          job.jobName.toLowerCase().includes(filteringText.toLowerCase()) ||
          job.prompt.toLowerCase().includes(filteringText.toLowerCase()) ||
          getAgentName(job.agentId)
            .toLowerCase()
            .includes(filteringText.toLowerCase())
        );
      }
      return true;
    }) || [];
  const tabCounts = {
    all: allTasksData?.total || 0,
    idle: allTasksData?.jobs.filter((t) => t.status === "idle").length || 0,
    busy:
      allTasksData?.jobs.filter(
        (t) => t.status === "busy" || t.status === "scheduled_for_execution"
      ).length || 0,
    completed:
      allTasksData?.jobs.filter((t) => t.status === "completed").length || 0,
    interrupted:
      allTasksData?.jobs.filter((t) => t.status === "interrupted").length || 0,
    error: allTasksData?.jobs.filter((t) => t.status === "error").length || 0,
  };
  return {
    queryClient,
    pageSize,
    taskIdFromUrl,
    handleViewTask,
    handleBackToTasks,
    taskLogs,
    createTaskMutation,
    executeTaskMutation,
    clarificationConflict,
    executionError,
    deleteTaskMutation,
    resetForm,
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
    searchParams,
    setSearchParams,
    selectedItems,
    setSelectedItems,
    showCreateModal,
    setShowCreateModal,
    showExecuteModal,
    setShowExecuteModal,
    executingTask,
    setExecutingTask,
    filteringText,
    setFilteringText,
    currentPageIndex,
    setCurrentPageIndex,
    activeTabId,
    setActiveTabId,
    recentlyViewedTasks,
    setRecentlyViewedTasks,
    taskDetailTabId,
    setTaskDetailTabId,
    formData,
    setFormData,
    humanResponse,
    setHumanResponse,
    tasksData,
    allTasksData,
    agentsData,
    specificTask,
  };
}
export type JobsState = ReturnType<typeof useJobs>;
