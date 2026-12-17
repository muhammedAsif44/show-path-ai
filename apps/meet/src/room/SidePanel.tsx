import { ListChecks, MessageSquare, Send } from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent } from 'react';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { usePresenterName } from '@/lib/presenter';
import { cn } from '@/lib/utils';
import type { ChatItem, MeetingState } from '@/room/meetingState';

interface Props {
  chat: ChatItem[];
  plan: MeetingState['plan'];
  /** Called with the text. Resolves true if the message was sent. */
  onSendChat: (text: string) => Promise<boolean>;
}

const MAX_CHAT_LENGTH = 2000;

export function SidePanel({ chat, plan, onSendChat }: Props) {
  return (
    <Tabs defaultValue="chat" className="flex h-full min-h-0 flex-col gap-0">
      <TabsList className="mx-4 mt-4 w-auto">
        <TabsTrigger value="chat">
          <MessageSquare aria-hidden="true" /> Chat
        </TabsTrigger>
        <TabsTrigger value="plan">
          <ListChecks aria-hidden="true" /> Plan
        </TabsTrigger>
      </TabsList>

      <TabsContent value="chat" className="flex min-h-0 flex-1 flex-col">
        <ChatTab chat={chat} onSendChat={onSendChat} />
      </TabsContent>

      <TabsContent value="plan" className="min-h-0 flex-1 overflow-y-auto p-5">
        <PlanTab plan={plan} />
      </TabsContent>
    </Tabs>
  );
}

function ChatTab({ chat, onSendChat }: Pick<Props, 'chat' | 'onSendChat'>) {
  const presenterName = usePresenterName();
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const [failed, setFailed] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  // Keep the newest message in view.
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'end' });
  }, [chat.length]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim() || sending) return;
    setSending(true);
    setFailed(false);
    const ok = await onSendChat(text);
    setSending(false);
    if (ok) setText('');
    else setFailed(true);
  }

  return (
    <>
      <div
        role="log"
        aria-live="polite"
        aria-label="Chat messages"
        className="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 py-4"
      >
        {chat.length === 0 ? (
          <p className="text-muted-foreground">
            Ask {presenterName} anything here, or just speak. She can hear you.
          </p>
        ) : (
          chat.map((item) => (
            <div
              key={item.id}
              className={cn(
                'border-l-4 pl-3',
                item.from === 'maya'
                  ? 'border-primary'
                  : item.from === 'staff'
                    ? 'border-mint'
                    : 'border-border',
              )}
            >
              <p className="text-sm font-semibold">
                {item.from === 'maya'
                  ? presenterName
                  : item.from === 'staff'
                    ? (item.name ?? 'Support team')
                    : 'You'}
              </p>
              <p className="whitespace-pre-wrap break-words">{item.text}</p>
            </div>
          ))
        )}
        <div ref={endRef} />
      </div>

      <form onSubmit={submit} className="border-t p-4">
        {failed && (
          <p role="alert" className="mb-2 text-sm text-destructive">
            Your message was not sent. Check your connection and try again.
          </p>
        )}
        <div className="flex gap-2">
          <Input
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={MAX_CHAT_LENGTH}
            placeholder="Type a message"
            aria-label="Message"
            autoComplete="off"
            className="h-11 rounded-xl bg-card"
          />
          <Button
            type="submit"
            size="icon-lg"
            disabled={!text.trim() || sending}
            className="size-11 rounded-xl"
            aria-label="Send message"
          >
            <Send />
          </Button>
        </div>
      </form>
    </>
  );
}

function PlanTab({ plan }: { plan: MeetingState['plan'] }) {
  const presenterName = usePresenterName();
  if (!plan || plan.items.length === 0) {
    return (
      <p className="text-muted-foreground">
        Your learning plan will appear here once {presenterName} starts.
      </p>
    );
  }
  const label = { todo: 'To do', active: 'Now', done: 'Done' } as const;
  return (
    <ol className="space-y-3">
      {plan.items.map((item) => (
        <li key={item.id} className="flex items-start gap-3">
          <span
            aria-hidden="true"
            className={cn(
              'mt-1.5 size-3 shrink-0 rounded-full border-2',
              item.state === 'done' && 'border-mint bg-mint',
              item.state === 'active' && 'border-primary bg-primary',
              item.state === 'todo' && 'border-input',
            )}
          />
          <span className={cn(item.state === 'done' && 'text-muted-foreground line-through')}>
            {item.title} <span className="sr-only">({label[item.state]})</span>
          </span>
        </li>
      ))}
    </ol>
  );
}
