// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
import { useState, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { apiClient } from "../common/api-client/api-clients";
import { fetchSignalUploadsBucket } from "../common/helpers/platform-config";
import {
  Signal,
  ListSignalsResponse,
  CreateSignalRequest,
  UpdateSignalRequest,
  SignalFormData,
  Agent,
} from "../types/multi-agent";
export function useSignals() {
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedItems, setSelectedItems] = useState<Signal[]>([]);
  const [showCreateModal, setShowCreateModal] = useState(false);
  // When set, the modal opens in edit mode, prefilled from the signal
  // currently being edited. Kept as a separate state from the create
  // modal so the two flows can coexist without confusion.
  const [editingSignalId, setEditingSignalId] = useState<string | null>(null);
  const [filteringText, setFilteringText] = useState("");
  const [currentPageIndex, setCurrentPageIndex] = useState(1);
  const [activeTabId, setActiveTabId] = useState("all");
  const pageSize = 10;

  // Get signalId from URL params if present
  const signalIdFromUrl = searchParams.get("signalId");

  // Form state for creating new signal
  const [formData, setFormData] = useState<SignalFormData>({
    signalName: "",
    signalType: "s3_file_upload",
    agentId: "",
    description: "",
    configuration: {
      bucketName: "",
      prefix: "",
      fileTypes: ["*"],
    },
    enabled: true,
    // autoExecute defaults to false so the signal creates an inbox job
    // that the user can review and run manually. Flip to true for
    // fully-autonomous S3 -> agent flows.
    autoExecute: false,
  });

  // Handle signal viewing
  const handleViewSignal = (signal: Signal) => {
    setSearchParams({ signalId: signal.signalId });
  };

  const handleBackToSignals = () => {
    setSearchParams({});
  };

  // Fetch signals
  const { data: signalsData } = useQuery({
    queryKey: ["signals", activeTabId, filteringText, currentPageIndex],
    queryFn: () => {
      const statusFilter = activeTabId === "all" ? undefined : activeTabId;

      return apiClient.multiAgentClient.listSignals({
        status: statusFilter,
        page: currentPageIndex,
        pageSize: pageSize,
      });
    },
    staleTime: 5 * 60 * 1000,
    refetchOnWindowFocus: false,
    refetchInterval: false,
  });

  // Fetch all signals for tab counts
  const { data: allSignalsData } = useQuery({
    queryKey: ["all-signals-for-counts"],
    queryFn: () => apiClient.multiAgentClient.listSignals({ pageSize: 1000 }),
    staleTime: 5 * 60 * 1000,
    refetchOnWindowFocus: false,
    refetchInterval: false,
  });

  // Fetch agents for dropdown
  const { data: agentsData } = useQuery({
    queryKey: ["agents-for-signals"],
    queryFn: () => apiClient.multiAgentClient.listAgents({ pageSize: 100 }),
  });

  // The single S3 bucket ambient signals are allowed to watch. The
  // backend rejects any other bucket name, so the form field below is
  // prefilled and read-only rather than free text.
  const { data: signalUploadsBucket } = useQuery({
    queryKey: ["signal-uploads-bucket"],
    queryFn: fetchSignalUploadsBucket,
    staleTime: Infinity,
  });

  // Prefill the bucket name once it's known, for the "create" flow
  // (the field is read-only so this is the only way it gets set).
  useEffect(() => {
    if (signalUploadsBucket) {
      setFormData((prev) =>
        prev.configuration.bucketName
          ? prev
          : {
              ...prev,
              configuration: {
                ...prev.configuration,
                bucketName: signalUploadsBucket,
              },
            }
      );
    }
  }, [signalUploadsBucket]);

  // Fetch specific signal if signalId in URL
  const { data: specificSignal } = useQuery({
    queryKey: ["signal", signalIdFromUrl],
    queryFn: () =>
      signalIdFromUrl
        ? apiClient.multiAgentClient.getSignal(signalIdFromUrl)
        : null,
    enabled: !!signalIdFromUrl,
  });

  // Create signal mutation
  const createSignalMutation = useMutation({
    mutationFn: (signalData: CreateSignalRequest) =>
      apiClient.multiAgentClient.createSignal(signalData),
    onSuccess: (newSignal) => {
      queryClient.setQueryData(
        ["signals", activeTabId, filteringText, currentPageIndex],
        (old: ListSignalsResponse | undefined) => {
          if (!old) return old;
          return {
            ...old,
            signals: [newSignal, ...old.signals],
            total: old.total + 1,
          };
        }
      );

      queryClient.setQueryData(
        ["all-signals-for-counts"],
        (old: ListSignalsResponse | undefined) => {
          if (!old) return old;
          return {
            ...old,
            signals: [newSignal, ...old.signals],
            total: old.total + 1,
          };
        }
      );

      queryClient.invalidateQueries({ queryKey: ["signals"] });
      queryClient.invalidateQueries({ queryKey: ["all-signals-for-counts"] });

      setShowCreateModal(false);
      resetForm();
    },
  });

  // Delete signal mutation
  const deleteSignalMutation = useMutation({
    mutationFn: (signalId: string) =>
      apiClient.multiAgentClient.deleteSignal(signalId),
    onSuccess: (_, deletedSignalId) => {
      queryClient.setQueryData(
        ["signals", activeTabId, filteringText, currentPageIndex],
        (old: ListSignalsResponse | undefined) => {
          if (!old) return old;
          return {
            ...old,
            signals: old.signals.filter(
              (signal: Signal) => signal.signalId !== deletedSignalId
            ),
            total: old.total - 1,
          };
        }
      );

      queryClient.setQueryData(
        ["all-signals-for-counts"],
        (old: ListSignalsResponse | undefined) => {
          if (!old) return old;
          return {
            ...old,
            signals: old.signals.filter(
              (signal: Signal) => signal.signalId !== deletedSignalId
            ),
            total: old.total - 1,
          };
        }
      );

      queryClient.invalidateQueries({ queryKey: ["signals"] });
      queryClient.invalidateQueries({ queryKey: ["all-signals-for-counts"] });

      setSelectedItems([]);
    },
  });

  // Toggle signal status mutation
  const toggleSignalMutation = useMutation({
    mutationFn: ({
      signalId,
      enabled,
    }: {
      signalId: string;
      enabled: boolean;
    }) => apiClient.multiAgentClient.updateSignal(signalId, { enabled }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["signals"] });
      queryClient.invalidateQueries({ queryKey: ["all-signals-for-counts"] });
    },
  });

  // Update signal mutation (edit modal)
  const updateSignalMutation = useMutation({
    mutationFn: ({
      signalId,
      updates,
    }: {
      signalId: string;
      updates: UpdateSignalRequest;
    }) => apiClient.multiAgentClient.updateSignal(signalId, updates),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["signals"] });
      queryClient.invalidateQueries({ queryKey: ["all-signals-for-counts"] });
      queryClient.invalidateQueries({ queryKey: ["signal"] });
      setEditingSignalId(null);
      setSelectedItems([]);
      resetForm();
    },
  });

  const resetForm = () => {
    setFormData({
      signalName: "",
      signalType: "s3_file_upload",
      agentId: "",
      description: "",
      configuration: {
        bucketName: signalUploadsBucket || "",
        prefix: "",
        fileTypes: ["*"],
      },
      enabled: true,
      autoExecute: false,
    });
  };

  const handleCreateSignal = () => {
    createSignalMutation.mutate({
      signalName: formData.signalName,
      signalType: formData.signalType,
      agentId: formData.agentId,
      description: formData.description,
      configuration: formData.configuration,
      enabled: formData.enabled,
      autoExecute: formData.autoExecute,
    });
  };

  const handleDeleteSelected = () => {
    selectedItems.forEach((signal) => {
      deleteSignalMutation.mutate(signal.signalId);
    });
  };

  const handleEditSelected = () => {
    if (selectedItems.length !== 1) return;
    const signal = selectedItems[0];
    setEditingSignalId(signal.signalId);
    setFormData({
      signalName: signal.signalName,
      signalType: signal.signalType,
      agentId: signal.agentId,
      description: signal.description || "",
      configuration: {
        bucketName: signal.configuration?.bucketName || "",
        prefix: signal.configuration?.prefix || "",
        suffix: signal.configuration?.suffix || "",
        fileTypes: signal.configuration?.fileTypes || ["*"],
      },
      enabled: signal.enabled,
      autoExecute: Boolean(signal.autoExecute),
    });
  };

  const handleUpdateSignal = () => {
    if (!editingSignalId) return;
    // Only send fields the backend's update_signal handler accepts:
    // signalName, description, configuration, enabled, autoExecute.
    updateSignalMutation.mutate({
      signalId: editingSignalId,
      updates: {
        signalName: formData.signalName,
        description: formData.description,
        configuration: formData.configuration,
        enabled: formData.enabled,
        autoExecute: formData.autoExecute,
      },
    });
  };

  const handleToggleSignal = (signal: Signal) => {
    toggleSignalMutation.mutate({
      signalId: signal.signalId,
      enabled: !signal.enabled,
    });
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

  // Apply filtering to the signals
  const filteredSignals =
    signalsData?.signals.filter((signal) => {
      // Apply status filtering based on active tab
      if (activeTabId !== "all") {
        const status = signal.enabled ? "active" : "inactive";
        if (status !== activeTabId) {
          return false;
        }
      }

      // Apply text filtering
      if (filteringText) {
        return (
          signal.signalName
            .toLowerCase()
            .includes(filteringText.toLowerCase()) ||
          signal.description
            .toLowerCase()
            .includes(filteringText.toLowerCase()) ||
          getAgentName(signal.agentId)
            .toLowerCase()
            .includes(filteringText.toLowerCase())
        );
      }

      return true;
    }) || [];

  const tabCounts = {
    all: allSignalsData?.total || 0,
    active: allSignalsData?.signals.filter((s) => s.enabled).length || 0,
    inactive: allSignalsData?.signals.filter((s) => !s.enabled).length || 0,
  };

  return {
    specificSignal,
    handleBackToSignals,
    handleToggleSignal,
    getAgentName,
    formatTimestamp,
    activeTabId,
    setActiveTabId,
    tabCounts,
    filteredSignals,
    toggleSignalMutation,
    selectedItems,
    setSelectedItems,
    filteringText,
    setFilteringText,
    handleViewSignal,
    handleEditSelected,
    handleDeleteSelected,
    deleteSignalMutation,
    currentPageIndex,
    setCurrentPageIndex,
    signalsData,
    pageSize,
    showCreateModal,
    setShowCreateModal,
    editingSignalId,
    setEditingSignalId,
    resetForm,
    handleUpdateSignal,
    handleCreateSignal,
    updateSignalMutation,
    createSignalMutation,
    formData,
    setFormData,
    agentOptions,
    signalUploadsBucket,
  };
}
