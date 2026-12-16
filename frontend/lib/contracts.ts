export type Session = {
  token: string;
  role: "admin" | "operator";
  expires_at: string;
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
