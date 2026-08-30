import { useChat } from "@ai-sdk/react"
import { type Session } from "@supabase/supabase-js"
import { DefaultChatTransport, type UIMessage } from "ai"
import {
  AlertCircle,
  LogOut,
  MessageSquarePlus,
  Send,
} from "lucide-react"
import { type FormEvent, useMemo, useState } from "react"

import {
  Alert,
  AlertDescription,
  AlertTitle,
} from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import heroImage from "@/assets/hero.png"
import { env } from "@/lib/env"
import { supabase } from "@/lib/supabase"

type HomePageProps = {
  session: Session
}

function MessageBubble({ message }: { message: UIMessage }) {
  const isUser = message.role === "user"

  return (
    <div className={isUser ? "flex justify-end" : "flex justify-start"}>
      <div
        className={
          isUser
            ? "max-w-[78%] rounded-lg bg-primary px-3 py-2 text-sm leading-6 text-primary-foreground"
            : "max-w-[78%] rounded-lg border bg-card px-3 py-2 text-sm leading-6 text-card-foreground"
        }
      >
        {message.parts.map((part, index) =>
          part.type === "text" ? (
            <span key={`${message.id}-${index}`}>{part.text}</span>
          ) : null,
        )}
      </div>
    </div>
  )
}

export function HomePage({ session }: HomePageProps) {
  const [input, setInput] = useState("")
  const [hasActiveChat, setHasActiveChat] = useState(false)
  const transport = useMemo(
    () =>
      new DefaultChatTransport({
        api: `${env.apiBaseUrl}/chat/stream`,
        credentials: "omit",
        headers: { Authorization: `Bearer ${session.access_token}` },
      }),
    [session.access_token],
  )
  const { error, messages, sendMessage, status, stop } = useChat({ transport })
  const isResponding = status === "submitted" || status === "streaming"

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()

    const text = input.trim()
    if (!text || status !== "ready") {
      return
    }

    sendMessage({ text })
    setInput("")
  }

  return (
    <main className="flex min-h-svh flex-col bg-background text-foreground md:flex-row">
      <aside className="flex w-full shrink-0 flex-col border-b bg-sidebar text-sidebar-foreground md:min-h-svh md:w-[292px] md:border-b-0 md:border-r">
        <div className="border-b px-3 py-3">
          <div>
            <div className="text-lg font-medium leading-6">Document Copilot</div>
            <p className="text-sm leading-5 text-muted-foreground">
              SEC filing assistant
            </p>
          </div>
          <Button
            type="button"
            className="mt-5 h-10 w-full justify-start gap-2 rounded-md"
            onClick={() => setHasActiveChat(true)}
          >
            <MessageSquarePlus className="size-4" aria-hidden="true" />
            New chat
          </Button>
        </div>

        <nav className="flex-1 px-3 py-5" aria-label="Conversations">
          <div className="text-sm font-medium text-muted-foreground">
            Conversations
          </div>
          <div className="mt-8 text-center text-sm text-muted-foreground">
            No conversations yet.
          </div>
        </nav>

        <div className="px-3 pb-3">
          <div className="mx-auto mb-3 hidden aspect-square w-full max-w-[244px] items-center justify-center overflow-hidden rounded-full bg-foreground md:flex">
            <img
              src={heroImage}
              alt=""
              className="h-3/5 w-3/5 object-contain"
              aria-hidden="true"
            />
          </div>
          <Button
            type="button"
            variant="outline"
            className="h-9 w-full gap-2 rounded-md"
            onClick={() => void supabase.auth.signOut()}
          >
            <LogOut className="size-4" aria-hidden="true" />
            Sign out
          </Button>
        </div>
      </aside>

      <section className="flex min-h-[560px] min-w-0 flex-1 flex-col md:border-r">
        <div className="flex flex-1 flex-col">
          {!hasActiveChat ? (
            <div className="flex flex-1 items-center justify-center px-6 text-center md:px-8">
              <div className="max-w-xl">
                <div className="text-4xl font-semibold leading-tight text-foreground md:text-5xl">
                  Start a conversation
                </div>
                <p className="mt-8 text-base leading-7 text-muted-foreground">
                  Choose an existing thread from the sidebar or create a new chat
                  to ask questions about SEC filings.
                </p>
              </div>
            </div>
          ) : (
            <div className="flex flex-1 flex-col gap-3 overflow-y-auto px-4 py-6 md:px-8 md:py-8">
              {messages.length === 0 ? (
                <div className="flex flex-1 items-center justify-center text-center text-sm text-muted-foreground">
                  Ask a filing question.
                </div>
              ) : (
                messages.map((message) => (
                  <MessageBubble key={message.id} message={message} />
                ))
              )}
            </div>
          )}
        </div>

        {error ? (
          <Alert variant="destructive" className="mx-4 mb-4 md:mx-8">
            <AlertCircle className="size-4" aria-hidden="true" />
            <AlertTitle>Chat failed</AlertTitle>
            <AlertDescription>{error.message}</AlertDescription>
          </Alert>
        ) : null}

        {hasActiveChat ? (
          <form
            className="flex flex-col gap-3 border-t px-4 py-4 sm:flex-row md:px-8"
            onSubmit={handleSubmit}
          >
            <Input
              value={input}
              onChange={(event) => setInput(event.currentTarget.value)}
              disabled={status !== "ready"}
              placeholder="Ask about Apple revenue mix..."
              className="h-11 rounded-md"
            />
            {isResponding ? (
              <Button
                type="button"
                variant="outline"
                className="h-11 rounded-md"
                onClick={stop}
              >
                Stop
              </Button>
            ) : (
              <Button
                type="submit"
                className="h-11 gap-2 rounded-md"
                disabled={!input.trim()}
              >
                <Send className="size-4" aria-hidden="true" />
                Send
              </Button>
            )}
          </form>
        ) : null}
      </section>
    </main>
  )
}
