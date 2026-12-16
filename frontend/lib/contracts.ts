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

export type Source = Draft & { title: string; expires_at: string | null };
export type SourceList = { items: Source[]; next_cursor: string | null };
export type Preview = {
  version_id: string;
  state: "draft";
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
