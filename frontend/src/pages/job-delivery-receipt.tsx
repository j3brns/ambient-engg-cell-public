import {
  Box,
  Container,
  Header,
  SpaceBetween,
} from "@cloudscape-design/components";
import type { HandoverDelivery } from "../types/multi-agent";

const phases = {
  claimed: "Clarification claimed",
  sending: "Queue acknowledgement unresolved",
  acknowledged: "Queue acknowledged",
};

function hasText(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function utcTimestamp(value: unknown) {
  if (typeof value !== "string") return;
  // The receipt writer stores UTC timestamps without a timezone suffix.
  const timestamp = /(?:Z|[+-]\d\d:\d\d)$/.test(value) ? value : `${value}Z`;
  const date = new Date(timestamp);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

export default function JobDeliveryReceipt({
  receipt,
}: {
  receipt?: HandoverDelivery;
}) {
  const recordedAt = utcTimestamp(receipt?.recordedAt);
  if (
    typeof receipt?.phase !== "string" ||
    !Object.prototype.hasOwnProperty.call(phases, receipt.phase) ||
    !hasText(receipt.revision) ||
    !recordedAt ||
    (receipt.phase === "acknowledged" && !hasText(receipt.messageId))
  ) {
    return null;
  }

  const details = [
    ["Handover revision", receipt.revision],
    ["Admission ID", receipt.admissionId],
    ["Phase recorded at (UTC)", recordedAt],
    [
      "Acknowledged SQS message ID",
      receipt.phase === "acknowledged" ? receipt.messageId : undefined,
    ],
    ["Worker observed SQS message ID", receipt.observedMessageId],
    [
      "Worker observed at (UTC)",
      hasText(receipt.observedMessageId)
        ? utcTimestamp(receipt.observedAt)
        : undefined,
    ],
  ];

  return (
    <Container header={<Header variant="h2">Clarification delivery</Header>}>
      <SpaceBetween size="xs">
        <Box fontWeight="bold">{phases[receipt.phase]}</Box>
        <Box variant="p">See the job status for the execution outcome.</Box>
        {details.map(([label, value]) =>
          hasText(value) ? (
            <div key={label}>
              <Box variant="awsui-key-label">{label}</Box>
              <Box variant="code">{value}</Box>
            </div>
          ) : null
        )}
      </SpaceBetween>
    </Container>
  );
}
