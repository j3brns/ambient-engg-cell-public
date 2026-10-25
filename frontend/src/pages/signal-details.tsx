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
  Grid,
} from "@cloudscape-design/components";
import BaseAppLayout from "../components/base-app-layout";
import { SignalActivity } from "../types/multi-agent";
import type { useSignals } from "./use-signals";
type Props = Pick<
  ReturnType<typeof useSignals>,
  | "handleBackToSignals"
  | "handleToggleSignal"
  | "getAgentName"
  | "formatTimestamp"
> & {
  specificSignal: NonNullable<ReturnType<typeof useSignals>["specificSignal"]>;
};
export function SignalDetails({
  specificSignal,
  handleBackToSignals,
  handleToggleSignal,
  getAgentName,
  formatTimestamp,
}: Props) {
  return (
    <BaseAppLayout
      content={
        <SpaceBetween size="l">
          <Header
            variant="h1"
            actions={
              <SpaceBetween direction="horizontal" size="xs">
                <Button iconName="arrow-left" onClick={handleBackToSignals}>
                  Back to Signals
                </Button>
                <Button
                  variant={specificSignal.enabled ? "normal" : "primary"}
                  onClick={() => handleToggleSignal(specificSignal)}
                >
                  {specificSignal.enabled ? "Disable" : "Enable"}
                </Button>
              </SpaceBetween>
            }
          >
            {specificSignal.signalName}
          </Header>

          <Container>
            <Grid gridDefinition={[{ colspan: 8 }, { colspan: 4 }]}>
              <SpaceBetween direction="vertical" size="l">
                <div>
                  <Box variant="awsui-key-label">Signal ID</Box>
                  <Box variant="code">{specificSignal.signalId}</Box>
                </div>
                <div>
                  <Box variant="awsui-key-label">Agent</Box>
                  <Box>{getAgentName(specificSignal.agentId)}</Box>
                </div>
                <div>
                  <Box variant="awsui-key-label">Description</Box>
                  <Box>{specificSignal.description}</Box>
                </div>
                <div>
                  <Box variant="awsui-key-label">Configuration</Box>
                  <Box variant="code">
                    {JSON.stringify(specificSignal.configuration, null, 2)}
                  </Box>
                </div>
                {specificSignal.lastTriggered && (
                  <div>
                    <Box variant="awsui-key-label">Last Triggered</Box>
                    <Box>{formatTimestamp(specificSignal.lastTriggered)}</Box>
                  </div>
                )}
              </SpaceBetween>
              <SpaceBetween direction="vertical" size="l">
                <div>
                  <Box variant="awsui-key-label">Status</Box>
                  <StatusIndicator
                    type={specificSignal.enabled ? "success" : "stopped"}
                  >
                    {specificSignal.enabled ? "Active" : "Inactive"}
                  </StatusIndicator>
                </div>
                <div>
                  <Box variant="awsui-key-label">Type</Box>
                  <Badge color="blue">
                    {specificSignal.signalType.replace("_", " ")}
                  </Badge>
                </div>
                <div>
                  <Box variant="awsui-key-label">Trigger Count</Box>
                  <Box>{specificSignal.triggerCount || 0}</Box>
                </div>
                <div>
                  <Box variant="awsui-key-label">Created</Box>
                  <Box>{formatTimestamp(specificSignal.createdAt)}</Box>
                </div>
                <div>
                  <Box variant="awsui-key-label">Last Updated</Box>
                  <Box>{formatTimestamp(specificSignal.updatedAt)}</Box>
                </div>
              </SpaceBetween>
            </Grid>
          </Container>

          {/* Show recent signal activity */}
          {specificSignal.recentActivity &&
            specificSignal.recentActivity.length > 0 && (
              <Container header={<Header variant="h2">Recent Activity</Header>}>
                <Table
                  resizableColumns
                  columnDefinitions={[
                    {
                      id: "timestamp",
                      header: "Timestamp",
                      cell: (activity: SignalActivity) =>
                        formatTimestamp(activity.timestamp),
                    },
                    {
                      id: "event",
                      header: "Event",
                      cell: (activity: SignalActivity) => activity.event,
                    },
                    {
                      id: "payload",
                      header: "Payload",
                      cell: (activity: SignalActivity) => (
                        <Box variant="code" fontSize="body-s">
                          {JSON.stringify(activity.payload, null, 2)}
                        </Box>
                      ),
                    },
                    {
                      id: "status",
                      header: "Status",
                      cell: (activity: SignalActivity) => (
                        <StatusIndicator
                          type={
                            activity.status === "success" ? "success" : "error"
                          }
                        >
                          {activity.status}
                        </StatusIndicator>
                      ),
                    },
                  ]}
                  items={specificSignal.recentActivity}
                  trackBy="id"
                  empty={
                    <Box textAlign="center" color="inherit">
                      No recent activity
                    </Box>
                  }
                  variant="borderless"
                />
              </Container>
            )}
        </SpaceBetween>
      }
    />
  );
}
