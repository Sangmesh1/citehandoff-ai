import type { Region, Tier } from "./markets";

export type Session = {
  display_name?: string;
  workspace_id?: string;
  username?: string;
  region?: string;
  plan?: string;
  token: string;
  staff_id: string;
  role: "admin" | "operator";
  expires_at: string;
};

export type DeletionReceipt = {
  request_id: string;
  requested_at: string;
  status: "pending";
};

export type Account = {
  staff_id: string;
  username: string;
  display_name: string;
  email: string | null;
  role: Session["role"];
  workspace_id: string;
  region: Region;
  currency: string;
  plan: Tier;
  deletion_request: DeletionReceipt | null;
};

export type Draft = {
  source_id: string;
  version_id: string;
  revision: number;
  state: "draft";
};

export type SourceState = "draft" | "published" | "retired";
export type Source = Omit<Draft, "state"> & {
  title: string;
  expires_at: string | null;
  state: SourceState;
};
export type Publication =
  | { version_id: string; state: "published"; indexed: number }
  | { version_id: string; state: "retired" };
export type SourceList = { items: Source[]; next_cursor: string | null };
export type Preview = {
  version_id: string;
  state: SourceState;
  passages: { id: number; section: string; body: string }[];
};

export type ErrorResponse = {
  error: {
    code: string;
    message: string;
    field: string | null;
    request_id: string;
    retryable: boolean;
  };
};

export type Visitor = { conversation_id: string; token: string; expires_at: string };
export type Citation = {
  claim_no: number;
  passage_id: number;
  version_id: string;
  section: string;
  quote: string;
};
export type Turn = {
  turn_id: string;
  proposed_tool?: "prepare_lead";
  outcome: "answer" | "clarify" | "handoff";
  reply: string;
  citations: Citation[];
  handoff_id: string | null;
};
export type Hit = { passage_id: number; section: string; body: string };
export type CitedPassage = Hit & { title: string; version_id: string };
export type Status = "open" | "in_progress" | "resolved";
export type CaseItem = {
  id: string;
  turn_id: string;
  status: Status;
  reason: string;
  assignee_id: string | null;
};
export type CaseList = { items: CaseItem[]; next_cursor: string | null };
export type CaseDetail = Omit<CaseItem, "turn_id"> & {
  history: {question: string; reply: string}[];
  hits: Hit[];
  resolution: string | null;
};

export type LeadFields = {
  contact_method: "email" | "phone";
  contact_value: string;
  request: string;
};
export type LeadPreview = LeadFields & { preview_token: string };
export type LeadReceipt = { lead_id: string; status: "saved" };
export type InboxLead = LeadFields & { lead_id: string; off_hours: boolean; created_at: string };
export type LeadList = { items: InboxLead[]; next_cursor: string | null };

export type RunStatus = "queued" | "running" | "completed" | "failed";
export type Run = {
  run_id: string;
  suite: string;
  model: string;
  status: RunStatus;
  created_at: string;
};
export type Runs = {items: Run[]; next_cursor: string | null};
export type Evaluation = Pick<Run, "run_id" | "status"> & {
  error_code: string | null;
  failures: {case_id: string; code: string}[];
  metrics: null | {
    citation_support: {supported: number; claims: number; rate: number | null};
    handoff_recall: {routed: number; required: number; rate: number | null};
    answer_resolution: {correct: number; answerable: number; rate: number | null};
    lead_integrity: {saved_once: number; confirmed: number; unconfirmed_saves: number; rate: number | null};
  };
};
export type UsageReport = {
  from: string;
  to: string;
  conversations: number;
  handoffs_by_reason: Record<string, number>;
  leads: number;
  off_hours_leads: number;
  usage: {
    date: string;
    model: string;
    calls: number;
    input_tokens: number | null;
    output_tokens: number | null;
    cost_microusd: number | null;
  }[];
  chat_cost_microusd: number | null;
  index_cost_microusd: number | null;
  eval_cost_microusd: number | null;
  cost_per_conversation_microusd: number | null;
  incomplete_calls: number;
};
