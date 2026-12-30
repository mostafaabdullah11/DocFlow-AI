import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { useUiText } from "../../context/LanguageContext";
import { useAuth } from "../../context/AuthContext";
import { apiRequest } from "../../services/api";
import { errorMessage } from "../../services/workspaceService";
import { ResourceMessage, useWorkspaceResource } from "./WorkspaceUI";
import { V22Icon } from "../ui";

type Comment = {
  id: string;
  author_id: string;
  body: string;
  created_at: string;
  edited_at: string | null;
};

type Event = {
  id: string;
  kind: string;
  actor_id: string | null;
  action: string;
  at: string;
};

type Page<T> = {
  items: T[];
  total: number;
};

export default function LiveDocumentActivity({ id }: { id: string }) {
  const uiText = useUiText();
  const { user } = useAuth();

  const [commentPage, setCommentPage] = useState(1);
  const [eventPage, setEventPage] = useState(1);
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const base = `/documents/${encodeURIComponent(id)}`;

  const loadComments = useCallback(
    (signal: AbortSignal) =>
      apiRequest<Page<Comment>>(`${base}/comments`, {
        requiresAuth: true,
        signal,
        query: { page: commentPage, size: 20 },
      }),
    [base, commentPage],
  );

  const loadEvents = useCallback(
    (signal: AbortSignal) =>
      apiRequest<Page<Event>>(`${base}/timeline`, {
        requiresAuth: true,
        signal,
        query: { page: eventPage, size: 20 },
      }),
    [base, eventPage],
  );

  const comments = useWorkspaceResource(loadComments);
  const events = useWorkspaceResource(loadEvents);

  function refresh() {
    setCommentPage(1);
    setEventPage(1);
    comments.refresh();
    events.refresh();
  }

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy || !draft.trim()) {
      return;
    }

    setBusy(true);
    setError("");
    setSuccess("");

    try {
      await apiRequest(
        editing
          ? `/comments/${encodeURIComponent(editing)}`
          : `${base}/comments`,
        {
          method: editing ? "PATCH" : "POST",
          requiresAuth: true,
          body: { body: draft.trim() },
        },
      );

      setEditing(null);
      setDraft("");
      setSuccess("Comment saved.");
      refresh();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  async function remove(commentId: string) {
    if (busy || !window.confirm("Delete this comment?")) {
      return;
    }

    setBusy(true);
    setError("");
    setSuccess("");

    try {
      await apiRequest(`/comments/${encodeURIComponent(commentId)}`, {
        method: "DELETE",
        requiresAuth: true,
      });

      if (editing === commentId) {
        setEditing(null);
        setDraft("");
      }

      setSuccess("Comment deleted.");
      refresh();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card-crisp p-5 space-y-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <span className="text-[10.5px] font-bold uppercase tracking-wider text-[#1D63ED]">
            COLLABORATION
          </span>
          <h3 className="text-[15px] font-bold text-[#101828] mt-0.5">
            Document activity
          </h3>
        </div>

        <button
          type="button"
          className="df-btn !min-h-[34px] !px-3 !text-[12px]"
          onClick={refresh}
        >
          <V22Icon name="refresh" size={14} />
          <span>{uiText("Refresh")}</span>
        </button>
      </div>

      {error && (
        <p
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-[12.5px] font-medium text-rose-800"
        >
          {error}
        </p>
      )}

      {success && (
        <p
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-[12.5px] font-semibold text-emerald-800"
        >
          {success}
        </p>
      )}

      <form onSubmit={save} className="space-y-3">
        <label className="block">
          <span className="block text-[12.5px] font-semibold text-[#344054] mb-1.5">
            {editing ? "Edit comment" : "Add comment"}
          </span>
          <textarea
            dir="auto"
            rows={3}
            required
            maxLength={2000}
            value={draft}
            disabled={busy}
            onChange={(e) => setDraft(e.target.value)}
            className="w-full rounded-xl border border-[#D0D5DD] bg-white p-3 text-[13px] text-[#101828] focus:outline-none focus:border-[#1D63ED]"
          />
        </label>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="submit"
            className="df-btn df-btn--primary !min-h-[36px]"
            disabled={busy || !draft.trim()}
          >
            Save comment
          </button>

          {editing && (
            <button
              type="button"
              className="df-btn !min-h-[36px]"
              disabled={busy}
              onClick={() => {
                setEditing(null);
                setDraft("");
              }}
            >
              {uiText("Cancel")}
            </button>
          )}
        </div>
      </form>

      <ResourceMessage loading={comments.loading} error={comments.error}>
        {comments.data && (
          <div className="space-y-3">
            {!comments.data.items.length && (
              <p className="text-[12.5px] text-[#667085]">No comments yet.</p>
            )}

            <div className="divide-y divide-[#F2F4F7]">
              {comments.data.items.map((c) => {
                const isOwn = c.author_id === user?.id;
                const avatar = isOwn
                  ? (user?.full_name?.slice(0, 2).toUpperCase() || "YO")
                  : c.author_id.slice(0, 2).toUpperCase();
                return (
                  <article key={c.id} className="py-3 flex items-start gap-3">
                    <span
                      className="dfv-avatar !w-7 !h-7 !text-[10px] mt-0.5"
                      data-tone={isOwn ? "blue" : "purple"}
                      aria-hidden="true"
                    >
                      {avatar}
                    </span>
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <small className="block text-[11.5px] font-medium text-[#667085]">
                        {isOwn ? "You" : c.author_id}
                        {" · "}
                        {new Date(c.created_at).toLocaleString()}
                        {c.edited_at && " · Edited"}
                      </small>

                      <p
                        dir="auto"
                        className="text-[13px] text-[#101828] whitespace-pre-wrap break-words"
                      >
                        {c.body}
                      </p>

                      {isOwn && (
                        <div className="flex items-center gap-2 pt-1">
                          <button
                            type="button"
                            className="df-btn !min-h-[28px] !px-2.5 !text-[11.5px]"
                            disabled={busy}
                            onClick={() => {
                              setEditing(c.id);
                              setDraft(c.body);
                            }}
                          >
                            Edit
                          </button>

                          <button
                            type="button"
                            className="df-btn !min-h-[28px] !px-2.5 !text-[11.5px]"
                            disabled={busy}
                            onClick={() => void remove(c.id)}
                          >
                            Delete
                          </button>
                        </div>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>

            <div className="flex items-center justify-between gap-2 pt-1 text-[12px] text-[#667085]">
              <button
                type="button"
                className="df-btn !min-h-[30px] !px-2.5 !text-[11.5px]"
                disabled={commentPage <= 1}
                onClick={() => setCommentPage((p) => p - 1)}
              >
                Previous comments
              </button>

              <span className="tabular-nums">
                {uiText("Page ")}
                {commentPage}
              </span>

              <button
                type="button"
                className="df-btn !min-h-[30px] !px-2.5 !text-[11.5px]"
                disabled={commentPage * 20 >= comments.data.total}
                onClick={() => setCommentPage((p) => p + 1)}
              >
                Next comments
              </button>
            </div>
          </div>
        )}
      </ResourceMessage>

      <div className="pt-3 border-t border-[#EAECF0] space-y-3">
        <h3 className="text-[14px] font-bold text-[#101828]">
          Activity timeline
        </h3>

        <ResourceMessage loading={events.loading} error={events.error}>
          {events.data && (
            <div className="space-y-3">
              {!events.data.items.length && (
                <p className="text-[12.5px] text-[#667085]">
                  No recorded activity.
                </p>
              )}

              <ol className="divide-y divide-[#F2F4F7]">
                {events.data.items.map((event) => (
                  <li
                    key={`${event.kind}:${event.id}`}
                    className="py-2.5 flex items-start gap-2.5"
                  >
                    <span className="w-2 h-2 rounded-full bg-[#1D63ED] mt-1.5 shrink-0" />
                    <div className="min-w-0">
                      <strong className="text-[13px] font-semibold text-[#101828] block">
                        {event.action}
                      </strong>
                      <p className="text-[11.5px] text-[#667085]">
                        {new Date(event.at).toLocaleString()}
                        {" · "}
                        {event.actor_id ?? "System"}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>

              <div className="flex items-center justify-between gap-2 pt-1 text-[12px] text-[#667085]">
                <button
                  type="button"
                  className="df-btn !min-h-[30px] !px-2.5 !text-[11.5px]"
                  disabled={eventPage <= 1}
                  onClick={() => setEventPage((p) => p - 1)}
                >
                  Previous events
                </button>

                <span className="tabular-nums">
                  {uiText("Page ")}
                  {eventPage}
                </span>

                <button
                  type="button"
                  className="df-btn !min-h-[30px] !px-2.5 !text-[11.5px]"
                  disabled={eventPage * 20 >= events.data.total}
                  onClick={() => setEventPage((p) => p + 1)}
                >
                  Next events
                </button>
              </div>
            </div>
          )}
        </ResourceMessage>
      </div>
    </section>
  );
}
