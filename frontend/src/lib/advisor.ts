// The advisor's conversation: one AI SDK chat per search (spec FR-6, FR-8, FR-10).
import { Chat, useChat } from '@ai-sdk/react';
import { type ChatStatus, DefaultChatTransport, type UIMessage } from 'ai';
import { useCallback, useState } from 'react';

export const CHAT_API = '/api/chat';

/** One question and the advisor's answer so far. The first question is the search itself. */
export type Exchange = { key: string; question: string; answer: string };

export function messageText(message: UIMessage): string {
  return message.parts.map((part) => (part.type === 'text' ? part.text : '')).join('');
}

export function exchanges(messages: readonly UIMessage[]): Exchange[] {
  const result: Exchange[] = [];
  for (const message of messages) {
    if (message.role === 'user') {
      result.push({ key: message.id, question: messageText(message), answer: '' });
    } else if (message.role === 'assistant') {
      const last = result.at(-1);
      if (last) last.answer += messageText(message);
    }
  }
  return result;
}

export type Advisor = {
  messages: UIMessage[];
  status: ChatStatus;
  error: Error | undefined;
  /** The user pressed Stop on the last answer. */
  stopped: boolean;
  /** A new conversation about these panels, opened by the search text. */
  start: (question: string, uids: number[]) => void;
  /** Stop and forget the conversation: a new search is on its way. */
  clear: () => void;
  ask: (question: string) => void;
  retry: () => void;
  stop: () => void;
};

const idle = () => new Chat<UIMessage>({});

export function useAdvisor(): Advisor {
  const [chat, setChat] = useState(idle);
  const [stopped, setStopped] = useState(false);
  const { messages, status, error } = useChat({ chat });

  const start = useCallback(
    (question: string, uids: number[]) => {
      void chat.stop();
      // Each request carries the uids of the ten panels; the server rebuilds the catalog from them.
      const next = new Chat<UIMessage>({
        transport: new DefaultChatTransport<UIMessage>({ api: CHAT_API, body: { uids } }),
      });
      setChat(next);
      setStopped(false);
      void next.sendMessage({ text: question });
    },
    [chat],
  );

  const clear = useCallback(() => {
    void chat.stop();
    setChat(idle());
    setStopped(false);
  }, [chat]);

  const ask = useCallback(
    (question: string) => {
      setStopped(false);
      void chat.sendMessage({ text: question });
    },
    [chat],
  );

  const retry = useCallback(() => {
    setStopped(false);
    void chat.regenerate();
  }, [chat]);

  const stop = useCallback(() => {
    setStopped(true);
    void chat.stop();
  }, [chat]);

  return { messages, status, error, stopped, start, clear, ask, retry, stop };
}
