// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
import {
  Container,
  Header,
  SpaceBetween,
  Button,
  Table,
  Box,
  StatusIndicator,
  Badge,
  Pagination,
  TextFilter,
  Tabs,
  Link,
} from "@cloudscape-design/components";
import BaseAppLayout from "../components/base-app-layout";
import { Signal } from "../types/multi-agent";
import { useSignals } from "./use-signals";
import { SignalDetails } from "./signal-details";
import { SignalFormModal } from "./signal-form-modal";
export default function SignalsPage() {
  const signals = useSignals();
  const {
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
    setShowCreateModal,
  } = signals;
  if (signals.specificSignal) {
    return (
      <SignalDetails {...signals} specificSignal={signals.specificSignal} />
    );
  }

  return (
    <BaseAppLayout
      content={
        <SpaceBetween size="l">
          <Header
            variant="h1"
            description="Configure ambient signals to trigger agent responses"
            actions={
              <Button
                variant="primary"
                onClick={() => setShowCreateModal(true)}
              >
                Create New Signal
              </Button>
            }
          >
            Signal Management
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
                  label: `Active (${tabCounts.active})`,
                  id: "active",
                  content: null,
                },
                {
                  label: `Inactive (${tabCounts.inactive})`,
                  id: "inactive",
                  content: null,
                },
              ]}
            />

            <Table
              resizableColumns
              columnDefinitions={[
                {
                  id: "name",
                  header: "Signal Name",
                  cell: (signal: Signal) => (
                    <Link onFollow={() => handleViewSignal(signal)}>
                      {signal.signalName}
                    </Link>
                  ),
                  sortingField: "signalName",
                },
                {
                  id: "type",
                  header: "Type",
                  cell: (signal: Signal) => (
                    <Badge color="blue">
                      {signal.signalType.replace("_", " ")}
                    </Badge>
                  ),
                },
                {
                  id: "agent",
                  header: "Agent",
                  cell: (signal: Signal) => getAgentName(signal.agentId),
                },
                {
                  id: "status",
                  header: "Status",
                  cell: (signal: Signal) => (
                    <StatusIndicator
                      type={signal.enabled ? "success" : "stopped"}
                    >
                      {signal.enabled ? "Active" : "Inactive"}
                    </StatusIndicator>
                  ),
                },
                {
                  id: "triggers",
                  header: "Triggers",
                  cell: (signal: Signal) => signal.triggerCount || 0,
                },
                {
                  id: "lastTriggered",
                  header: "Last Triggered",
                  cell: (signal: Signal) =>
                    signal.lastTriggered
                      ? formatTimestamp(signal.lastTriggered)
                      : "Never",
                },
                {
                  id: "actions",
                  header: "Actions",
                  cell: (signal: Signal) => (
                    <SpaceBetween direction="horizontal" size="xs">
                      <Button
                        variant="normal"
                        onClick={() => handleToggleSignal(signal)}
                        loading={toggleSignalMutation.isPending}
                      >
                        {signal.enabled ? "Disable" : "Enable"}
                      </Button>
                    </SpaceBetween>
                  ),
                  minWidth: 110,
                },
              ]}
              items={filteredSignals}
              loadingText="Loading signals"
              selectedItems={selectedItems}
              onSelectionChange={({ detail }) =>
                setSelectedItems(detail.selectedItems)
              }
              selectionType="multi"
              trackBy="signalId"
              empty={
                <Box textAlign="center" color="inherit">
                  <b>No signals found</b>
                  <Box variant="p" color="inherit">
                    Create your first ambient signal to get started.
                  </Box>
                </Box>
              }
              filter={
                <TextFilter
                  filteringText={filteringText}
                  onChange={({ detail }) =>
                    setFilteringText(detail.filteringText)
                  }
                  filteringPlaceholder="Find signals"
                />
              }
              header={
                <Header
                  counter={`(${filteredSignals.length})`}
                  actions={
                    <SpaceBetween direction="horizontal" size="xs">
                      <Button
                        disabled={selectedItems.length !== 1}
                        onClick={handleEditSelected}
                      >
                        Edit Selected
                      </Button>
                      <Button
                        disabled={selectedItems.length === 0}
                        onClick={handleDeleteSelected}
                        loading={deleteSignalMutation.isPending}
                      >
                        Delete Selected
                      </Button>
                    </SpaceBetween>
                  }
                >
                  Ambient Signals
                </Header>
              }
              pagination={
                <Pagination
                  currentPageIndex={currentPageIndex}
                  onChange={({ detail }) =>
                    setCurrentPageIndex(detail.currentPageIndex)
                  }
                  pagesCount={Math.ceil((signalsData?.total || 0) / pageSize)}
                />
              }
            />
          </Container>

          <SignalFormModal {...signals} />
        </SpaceBetween>
      }
    />
  );
}
