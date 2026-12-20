import { useUiText } from "../../context/LanguageContext";
import { useCallback, useState } from "react";
import type { FormEvent } from "react";

import { useAuth } from "../../context/AuthContext";
import { apiRequest } from "../../services/api";
import { errorMessage } from "../../services/workspaceService";

import {
  ResourceMessage,
  useWorkspaceResource,
} from "./WorkspaceUI";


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


const button =
  "aries-btn aries-btn--outline";


export default function LiveDocumentActivity({
  id,
}: {
  id: string;
}) {
  const uiText = useUiText();


  const { user } = useAuth();

  const [commentPage, setCommentPage] =
    useState(1);

  const [eventPage, setEventPage] =
    useState(1);

  const [editing, setEditing] =
    useState<string | null>(null);

  const [draft, setDraft] =
    useState("");

  const [busy, setBusy] =
    useState(false);

  const [error, setError] =
    useState("");

  const [success, setSuccess] =
    useState("");


  const base =
    `/documents/${encodeURIComponent(id)}`;


  const loadComments = useCallback(

    (signal: AbortSignal) =>

      apiRequest<Page<Comment>>(
        `${base}/comments`,
        {
          requiresAuth: true,
          signal,
          query: {
            page: commentPage,
            size: 20,
          },
        },
      ),

    [base, commentPage],

  );


  const loadEvents = useCallback(

    (signal: AbortSignal) =>

      apiRequest<Page<Event>>(
        `${base}/timeline`,
        {
          requiresAuth: true,
          signal,
          query: {
            page: eventPage,
            size: 20,
          },
        },
      ),

    [base, eventPage],

  );


  const comments =
    useWorkspaceResource(loadComments);

  const events =
    useWorkspaceResource(loadEvents);


  function refresh() {

    setCommentPage(1);

    setEventPage(1);

    comments.refresh();

    events.refresh();

  }


  async function save(
    e: FormEvent<HTMLFormElement>,
  ) {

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

          body: {
            body: draft.trim(),
          },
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


  async function remove(
    commentId: string,
  ) {

    if (
      busy
      || !window.confirm("Delete this comment?")
    ) {
      return;
    }

    setBusy(true);

    setError("");

    setSuccess("");

    try {

      await apiRequest(
        `/comments/${encodeURIComponent(commentId)}`,
        {
          method: "DELETE",
          requiresAuth: true,
        },
      );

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

    <section className="aries-panel">

      <div className="aries-panel-header">

        <div>

          <span className="aries-eyebrow">
            COLLABORATION
          </span>

          <h3>
            Document activity
          </h3>

        </div>

        <button
          type="button"
          className={button}
          onClick={refresh}
        >{uiText("Refresh")}</button>

      </div>


      {error && (

        <p
          role="alert"
          className="local-message local-message--error"
        >
          {error}
        </p>

      )}


      {success && (

        <p role="status">
          {success}
        </p>

      )}


      <form
        onSubmit={save}
        className="local-form"
      >

        <label className="local-field">

          <span>
            {
              editing
                ? "Edit comment"
                : "Add comment"
            }
          </span>

          <textarea
            dir="auto"
            rows={3}
            required
            maxLength={2000}
            value={draft}
            disabled={busy}
            onChange={e =>
              setDraft(e.target.value)
            }
          />

        </label>


        <div className="local-actions">

          <button
            className="aries-btn aries-btn--primary"
            disabled={
              busy || !draft.trim()
            }
          >
            Save comment
          </button>

          {editing && (

            <button
              type="button"
              className={button}
              disabled={busy}
              onClick={() => {

                setEditing(null);

                setDraft("");

              }}
            >{uiText("Cancel")}</button>

          )}

        </div>

      </form>


      <ResourceMessage
        loading={comments.loading}
        error={comments.error}
      >

        {comments.data && (

          <>

            {!comments.data.items.length && (

              <p className="local-muted">
                No comments yet.
              </p>

            )}


            {comments.data.items.map(c => (

              <article
                key={c.id}
                className="border-b py-3"
              >

                <small>

                  {
                    c.author_id === user?.id
                      ? "You"
                      : c.author_id
                  }

                  {" · "}

                  {
                    new Date(
                      c.created_at
                    ).toLocaleString()
                  }

                  {c.edited_at && " · Edited"}

                </small>


                <p
                  dir="auto"
                  className="whitespace-pre-wrap break-words"
                >
                  {c.body}
                </p>


                {c.author_id === user?.id && (

                  <div className="local-actions">

                    <button
                      type="button"
                      className={button}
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
                      className={button}
                      disabled={busy}
                      onClick={() =>
                        void remove(c.id)
                      }
                    >
                      Delete
                    </button>

                  </div>

                )}

              </article>

            ))}


            <div className="local-pagination">

              <button
                type="button"
                className={button}
                disabled={commentPage <= 1}
                onClick={() =>
                  setCommentPage(p => p - 1)
                }
              >
                Previous comments
              </button>

              <span>{uiText("Page ")}{commentPage}
              </span>

              <button
                type="button"
                className={button}
                disabled={
                  commentPage * 20
                  >= comments.data.total
                }
                onClick={() =>
                  setCommentPage(p => p + 1)
                }
              >
                Next comments
              </button>

            </div>

          </>

        )}

      </ResourceMessage>


      <h3 className="font-semibold mt-5">
        Activity timeline
      </h3>


      <ResourceMessage
        loading={events.loading}
        error={events.error}
      >

        {events.data && (

          <>

            {!events.data.items.length && (

              <p className="local-muted">
                No recorded activity.
              </p>

            )}


            <ol>

              {events.data.items.map(event => (

                <li
                  key={`${event.kind}:${event.id}`}
                  className="border-b py-2"
                >

                  <strong>
                    {event.action}
                  </strong>

                  <p className="local-muted">

                    {
                      new Date(
                        event.at
                      ).toLocaleString()
                    }

                    {" · "}

                    {
                      event.actor_id
                      ?? "System"
                    }

                  </p>

                </li>

              ))}

            </ol>


            <div className="local-pagination">

              <button
                type="button"
                className={button}
                disabled={eventPage <= 1}
                onClick={() =>
                  setEventPage(p => p - 1)
                }
              >
                Previous events
              </button>

              <span>{uiText("Page ")}{eventPage}
              </span>

              <button
                type="button"
                className={button}
                disabled={
                  eventPage * 20
                  >= events.data.total
                }
                onClick={() =>
                  setEventPage(p => p + 1)
                }
              >
                Next events
              </button>

            </div>

          </>

        )}

      </ResourceMessage>

    </section>

  );

}