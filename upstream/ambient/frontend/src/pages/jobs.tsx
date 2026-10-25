// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
import JobDetail from "./jobs-detail";
import JobsList from "./jobs-list";
import { useJobs } from "./use-jobs";
export default function TasksPage() {
  const jobs = useJobs();
  return jobs.specificTask ? (
    <JobDetail {...jobs} specificTask={jobs.specificTask} />
  ) : (
    <JobsList {...jobs} />
  );
}
