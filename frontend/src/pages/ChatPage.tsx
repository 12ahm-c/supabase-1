import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';

import { ApiRequestError } from '../services/apiClient';
import { phase4Service } from '../services/phase4.service';
import type { ChatMessage } from '../types/api';
import { useAuth } from '../store/AuthContext';
import { DiagnosisCard } from '../components/DiagnosisCard';
import { FormattedAnswer } from '../components/FormattedAnswer';
import { phase3Service } from '../services/phase3.service';
import type { ChatSession, MetricSample } from '../types/api';

function TechnicianMark() {
  return <span className="technician-mark" aria-hidden="true"><svg viewBox="0 0 48 48"><circle cx="22" cy="21" r="15"/><path d="m8 35 28-27 4 4-27 28a5 5 0 0 1-7-5Z"/><path d="M26 27h14v11H26zm4 15h7m-9 0h11"/><path d="m19 13 2 5 5 2-5 2-2 5-2-5-5-2 5-2z"/></svg></span>;
}

function QuickIcon({ kind }: { kind: 'check' | 'clock' | 'spark' }) {
  return <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    {kind === 'check' ? <><rect x="3" y="4" width="18" height="17" rx="2"/><path d="M8 2v4m8-4v4M7 13l3 3 7-7"/></> : kind === 'clock' ? <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></> : <><path d="m12 3 1.7 5.3L19 10l-5.3 1.7L12 17l-1.7-5.3L5 10l5.3-1.7L12 3Z"/><path d="m19 15 .9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15Z"/></>}
  </svg>;
}

function WorkspaceIcon({ name }: { name: 'computer' | 'checks' | 'software' | 'history' | 'settings' | 'chat' }) {
  const shapes = {
    computer: <><rect x="3" y="4" width="18" height="13" rx="1.8"/><path d="M8 21h8m-4-4v4"/></>,
    checks: <><rect x="4" y="3" width="15" height="18" rx="2"/><path d="M8 8h7m-7 4h4m-4 4 2 2 5-5"/></>,
    software: <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
    history: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2M3 5v4h4"/></>,
    settings: <><circle cx="12" cy="12" r="3"/><path d="m19 13 2 1-2 4-2-1a8 8 0 0 1-2 1l-.4 2h-4L10 18l-2-1-2 1-2-4 2-1v-2l-2-1 2-4 2 1 2-1 .6-2h4L15 6l2 1 2-1 2 4-2 1z"/></>,
    chat: <><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H6l-3 2v-5.2A7.5 7.5 0 1 1 20 11.5Z"/><path d="M8 11h.01M12 11h.01M16 11h.01" strokeWidth="3"/></>,
  };
  return <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{shapes[name]}</svg>;
}

function NovaOrbEmblem() {
  return (
    <div className="nova-orb-emblem" aria-hidden="true">
      <svg viewBox="0 0 120 120">
        <defs>
          <radialGradient id="nova-orb-core" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#ffffff" />
            <stop offset="22%" stopColor="#9de8ff" />
            <stop offset="55%" stopColor="#5682ff" stopOpacity="0.65" />
            <stop offset="100%" stopColor="#1b2b68" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="nova-orb-ring" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#92f3e6" stopOpacity="0.85" />
            <stop offset="50%" stopColor="#8ba9ff" stopOpacity="0.7" />
            <stop offset="100%" stopColor="#5278e8" stopOpacity="0.25" />
          </linearGradient>
        </defs>
        <circle cx="60" cy="60" r="38" fill="url(#nova-orb-core)" />
        <ellipse cx="60" cy="60" rx="46" ry="18" transform="rotate(-28 60 60)" fill="none" stroke="url(#nova-orb-ring)" strokeWidth="1.6" />
        <ellipse cx="60" cy="60" rx="44" ry="16" transform="rotate(26 60 60)" fill="none" stroke="url(#nova-orb-ring)" strokeWidth="1.2" opacity="0.75" />
        <ellipse cx="60" cy="60" rx="22" ry="44" transform="rotate(14 60 60)" fill="none" stroke="#99b6ff" strokeWidth="1.1" opacity="0.55" />
        <circle cx="60" cy="60" r="6" fill="#efffff" />
      </svg>
    </div>
  );
}

export function ChatPage() {
  const { sessionId } = useParams();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { user, linkedDevice, hasLinkedDevice } = useAuth();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [content, setContent] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [streamingContent, setStreamingContent] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [showActions, setShowActions] = useState(false);
  const [showConversationList, setShowConversationList] = useState(false);
  const [openingPath, setOpeningPath] = useState<string | null>(null);
  const [decidingAction, setDecidingAction] = useState<string | null>(null);
  const [homeMetric, setHomeMetric] = useState<MetricSample | null>(null);
  const [homeChats, setHomeChats] = useState<ChatSession[]>([]);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const transcriptRef = useRef<HTMLDivElement>(null);
  const streamStartedRef = useRef(false);
  const firstName = user?.fullName?.trim().split(/\s+/)[0] || 'there';

  useEffect(() => {
    let active = true;
    if (hasLinkedDevice) void phase3Service.latestMetric().then((metric) => { if (active) setHomeMetric(metric); }).catch(() => { if (active) setHomeMetric(null); });
    else setHomeMetric(null);
    void phase4Service.chatSessions().then((items) => { if (active) setHomeChats(items.slice(0, 8)); }).catch(() => { if (active) setHomeChats([]); });
    return () => { active = false; };
  }, [sessionId, hasLinkedDevice]);

  const lastSync = linkedDevice?.lastSyncAt
    ? new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(linkedDevice.lastSyncAt))
    : 'No sync recorded';
  const measurementTime = homeMetric?.occurredAt
    ? new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(homeMetric.occurredAt))
    : 'No measurements yet';
  const suggestedPrompts = ['Why is my PC slow?', 'Find a file in my project', 'Check my system health'];

  const loadMessages = useCallback(async (clearError = true) => {
    if (!sessionId) return;
    try {
      const loadedMessages = await phase4Service.chatMessages(sessionId);
      // File paths and excerpts are intentionally ephemeral. Keep the just-returned
      // search card in memory when the new conversation URL triggers this reload.
      setMessages((current) => loadedMessages.map((loaded) => {
        const transient = current.find((message) => message.id === loaded.id && (message.workspaceResults || message.actionProposal));
        return transient ? { ...loaded, ...transient } : loaded;
      }));
      if (clearError) setError(null);
    } catch (e) {
      if (e instanceof ApiRequestError && e.code === 'NOT_FOUND') setError('This conversation is no longer available. Start a new chat to continue.');
      else setError(e instanceof Error ? e.message : 'Could not load messages.');
    } finally { setLoading(false); }
  }, [sessionId]);

  useEffect(() => {
    setLoading(true);
    if (sessionId) void loadMessages();
    else { setMessages([]); setLoading(false); }
  }, [sessionId, loadMessages]);

  useEffect(() => {
    const transcript = transcriptRef.current;
    if (transcript && typeof transcript.scrollTo === 'function') {
      transcript.scrollTo({ top: transcript.scrollHeight, behavior: 'smooth' });
    }
  }, [messages, streamingContent]);

  useEffect(() => {
    if (!sessionId) return;
    const interval = Number(import.meta.env.VITE_STATUS_POLL_INTERVAL_MS) || 60_000;
    const timer = window.setInterval(() => void loadMessages(), interval);
    return () => window.clearInterval(timer);
  }, [sessionId, loadMessages]);

  const requestDiagnostic = async () => {
    setError(null);
    try {
      const result = await phase4Service.createDiagnostic('', 'chat_escalation');
      navigate(`/diagnostics/${result.session.id}`);
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not start a quick check.'); }
  };

  const send = async (event: FormEvent) => {
    event.preventDefault();
    const messageText = content.trim();
    if (!messageText || sending) return;
    setSending(true);
    setStreamingContent('');
    streamStartedRef.current = false;
    setError(null);
    try {
      let activeSessionId = sessionId;
      if (!activeSessionId) {
        const session = await phase4Service.createChatSession(messageText.slice(0, 64), searchParams.get('diagnosticSessionId') ?? undefined);
        activeSessionId = session.id;
      }
      let result: Awaited<ReturnType<typeof phase4Service.sendChatMessage>>;
      if (import.meta.env.VITE_USE_MOCKS === 'true') {
        result = await phase4Service.sendChatMessage(activeSessionId, messageText);
      } else {
        const response = await phase4Service.streamChatMessage(activeSessionId, messageText);
        const reader = response.body!.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        let streamedText = '';
        let finalResult: typeof result | null = null;
        const handleFrame = (frame: string) => {
          let eventName = 'message';
          const dataLines: string[] = [];
          for (const line of frame.split(/\r?\n/)) {
            if (line.startsWith('event:')) eventName = line.slice(6).trim();
            else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart());
          }
          if (!dataLines.length) return;
          const payload = JSON.parse(dataLines.join('\n')) as { text?: string; status?: string; data?: typeof result; code?: string; message?: string };
          if (eventName === 'delta' && payload.text) {
            streamStartedRef.current = true;
            streamedText += payload.text;
            setStreamingContent(streamedText);
          } else if (eventName === 'result' && payload.data) finalResult = payload.data;
          else if (eventName === 'error') throw new ApiRequestError(503, { code: payload.code ?? 'INTERNAL', message: payload.message ?? 'The assistant could not complete this response.' });
        };
        while (true) {
          const { value, done } = await reader.read();
          buffer += decoder.decode(value, { stream: !done });
          const frames = buffer.split(/\r?\n\r?\n/);
          buffer = frames.pop() ?? '';
          frames.forEach(handleFrame);
          if (done) break;
        }
        if (buffer.trim()) handleFrame(buffer);
        if (!finalResult) throw new Error('The assistant response ended before completion. Please try again.');
        result = finalResult;
      }
      setMessages((current) => [...current, result.userMessage, result.assistantMessage]);
      setContent('');
      setStreamingContent('');
      setShowActions(false);
      if (!sessionId) navigate(`/chat/${activeSessionId}`, { replace: true });
    } catch (e) {
      if (e instanceof ApiRequestError && e.code === 'AI_UNAVAILABLE') setError('The technician is temporarily unavailable. Your message was not answered; please try again soon.');
      else if (e instanceof ApiRequestError && e.code === 'DEVICE_NOT_LINKED') setError('Connect a Windows computer first so the technician can use its device data.');
      else if (e instanceof ApiRequestError && e.code === 'AGENT_UPDATE_REQUIRED') setError('Update the computer assistant to the latest version from Computer setup, then try your search again.');
      else if (e instanceof ApiRequestError && e.code === 'ACTION_NEEDS_DETAILS') setError(e.message);
      else if (e instanceof ApiRequestError && e.code === 'UNSUPPORTED_ACTION') setError('That computer action is not available yet. The technician can tell you which actions are currently supported.');
      else if (e instanceof ApiRequestError && e.code === 'AGENT_TIMEOUT') setError('The computer assistant did not respond. Make sure it is running and connected, then try again.');
      else if (e instanceof ApiRequestError && e.code === 'NOT_FOUND') setError('This conversation is no longer available. Start a new chat to continue.');
      else setError(e instanceof Error ? e.message : 'Could not send your message.');
    } finally { setSending(false); setStreamingContent(''); streamStartedRef.current = false; }
  };

  const openWorkspaceFile = async (message: ChatMessage, path: string) => {
    if (!message.workspaceSearchTaskId || !window.confirm(`Open this item on the linked computer?\n\n${path}`)) return;
    setOpeningPath(path); setError(null);
    try {
      const result = await phase4Service.openWorkspaceFile(message.workspaceSearchTaskId, path);
      const notice: ChatMessage = {
        id: `workspace-${Date.now()}`, sessionId: message.sessionId, role: 'assistant',
        content: result.result?.message ?? (result.status === 'completed' ? 'Windows accepted the open request.' : 'The computer could not open this item.'),
        confidenceLevel: null, checkedItems: [], uncheckedItems: [], createdAt: new Date().toISOString(),
      };
      setMessages((current) => [...current, notice]);
    } catch (e) { setError(e instanceof Error ? e.message : 'The linked computer could not open this item.'); }
    finally { setOpeningPath(null); }
  };

  const decideComputerAction = async (message: ChatMessage, approved: boolean) => {
    const proposal = message.actionProposal;
    if (!proposal || proposal.status !== 'awaiting_approval' || decidingAction) return;
    setDecidingAction(proposal.actionId); setError(null);
    setMessages((current) => current.map((item) => item.id === message.id ? { ...item, actionProposal: { ...proposal, status: approved ? 'executing' : 'cancelled' } } : item));
    try {
      const result = await phase4Service.decideComputerAction(proposal.actionId, approved);
      setMessages((current) => current.map((item) => item.id === message.id ? { ...item, actionProposal: { ...proposal, status: result.status, result: result.result } } : item));
    } catch (e) {
      setMessages((current) => current.map((item) => item.id === message.id ? { ...item, actionProposal: { ...proposal, status: 'failed', result: { message: e instanceof Error ? e.message : 'The action could not be completed.' } } } : item));
    } finally { setDecidingAction(null); }
  };

  return (
    <section className={`chat-page${sessionId ? ' chat-page-session' : ' chat-page-home'}`}>
      <div className="chat-page-heading">
        <div>
          {!sessionId ? (
            <>
              <NovaOrbEmblem />
              <span className="chat-kicker">GOOD TO SEE YOU, {firstName.toUpperCase()}</span>
              <h1>What would you like help with?</h1>
              <p>I can explain your computer, find things in your projects, and help with tasks &mdash; with your approval.</p>
            </>
          ) : (
            <>
              <span className="chat-kicker">YOUR PC SUPPORT, ALWAYS CLEAR</span>
              <h1>Conversation with NOVA</h1>
              <p>{homeChats.find((chat) => chat.id === sessionId)?.title ?? 'Continue where you left off.'}</p>
            </>
          )}
        </div>
        {sessionId && (
          <div className="chat-conversation-controls">
            <button type="button" className="soft-action" aria-expanded={showConversationList} onClick={() => setShowConversationList((visible) => !visible)}>Recent chats</button>
            <button type="button" className="soft-action" onClick={() => { setMessages([]); setShowConversationList(false); navigate('/chat'); }}>New chat</button>
            {showConversationList && <nav className="chat-conversation-list" aria-label="Recent conversations">{homeChats.length ? homeChats.map((chat) => <Link key={chat.id} to={`/chat/${chat.id}`} aria-current={chat.id === sessionId ? 'page' : undefined} onClick={() => setShowConversationList(false)}><span>{chat.title || 'Conversation with NOVA'}</span><small>{new Intl.DateTimeFormat('en', { dateStyle: 'medium' }).format(new Date(chat.updatedAt))}</small></Link>) : <p>No previous conversations yet.</p>}</nav>}
          </div>
        )}
      </div>

      {error && <div className="chat-error" role="alert">{error}</div>}

      <div className="chat-workspace">
        <div className="chat-primary">
          {!sessionId ? (
            sending ? (
              <div className="chat-transcript chat-live-transcript" ref={transcriptRef} aria-live="polite">
                <article className="chat-message chat-user"><span className="chat-avatar">You</span><div className="chat-message-body"><strong>You</strong><FormattedAnswer text={content} /></div></article>
                <article className="chat-message chat-assistant chat-streaming-message"><TechnicianMark /><div className="chat-message-body"><strong>Smart Technician</strong>{streamingContent ? <FormattedAnswer text={streamingContent} /> : <div className="chat-thinking"><span className="chat-generating-dots" aria-label="Generating response"><i /><i /><i /></span><span>Thinking through your question...</span></div>}{streamingContent && <span className="chat-stream-cursor" aria-hidden="true" />}</div></article>
              </div>
            ) : (
              <>
                <div className="chat-composer-stack">
                  {showActions && <div className="chat-action-menu" role="menu"><button type="button" onClick={() => void requestDiagnostic()}><QuickIcon kind="check" />Run a quick check</button><Link to="/diagnostics"><QuickIcon kind="clock" />View checks</Link><Link to="/history/software-updates"><QuickIcon kind="spark" />Review software history</Link></div>}
                  <form className="chat-composer chat-composer-modern" onSubmit={(event) => void send(event)}>
                    <button type="button" className={`chat-add-button${showActions ? ' active' : ''}`} aria-label="More actions" aria-expanded={showActions} onClick={() => setShowActions((open) => !open)}><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m21.4 11.1-8.5 8.5a5.5 5.5 0 0 1-7.8-7.8l9.2-9.2a3.7 3.7 0 0 1 5.2 5.2l-9.2 9.2a1.9 1.9 0 0 1-2.6-2.6l8.5-8.5" /></svg></button>
                    <textarea ref={composerRef} aria-label="Describe your issue" placeholder="Ask about your computer or a project..." rows={1} maxLength={2000} value={content} onChange={(event) => setContent(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} />
                    <button type="submit" className="chat-send-button" disabled={sending || !content.trim()} aria-label="Send message" title="Send message"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14" /><path d="m13 5 7 7-7 7" /></svg></button>
                  </form>
                </div>
                <div className="chat-home-suggestions" aria-label="Suggested questions">
                  {suggestedPrompts.map((prompt) => <button type="button" className="chat-suggestion" key={prompt} onClick={() => { setContent(prompt); composerRef.current?.focus(); }}>{prompt}</button>)}
                </div>
                <section className="chat-home-recent" aria-label="Recent conversations">
                  <h2>Recent conversations</h2>
                  {homeChats.length ? homeChats.map((chat) => <Link to={`/chat/${chat.id}`} className="chat-home-recent-item" key={chat.id}><span>{chat.title}</span><small>{new Intl.DateTimeFormat('en', { dateStyle: 'medium' }).format(new Date(chat.updatedAt))}</small></Link>) : <p>No recent conversations yet. Start a new one here.</p>}
                </section>
              </>
            )
          ) : (
            <div className="chat-transcript" ref={transcriptRef} aria-live="polite">
              {loading && messages.length === 0 && <div className="chat-recent-empty" role="status">Loading conversation...</div>}
              {messages.map((message) => (
                <article key={message.id} className={`chat-message chat-${message.role}`}>
                  {message.role === 'assistant' ? <TechnicianMark /> : <span className="chat-avatar">You</span>}
                  <div className="chat-message-body">
                    <strong>{message.role === 'user' ? 'You' : 'Smart Technician'}</strong>
                    {message.role === 'assistant' && message.diagnosis ? <DiagnosisCard diagnosis={message.diagnosis} /> : <FormattedAnswer text={message.content} />}
                    {message.role === 'assistant' && message.workspaceResults && <div className="chat-workspace-results"><div className="chat-workspace-results-heading"><strong>Found on your computer</strong><span>{message.workspaceResults.items.length} result{message.workspaceResults.items.length === 1 ? '' : 's'}{typeof message.workspaceResults.scannedCount === 'number' ? ` · ${message.workspaceResults.scannedCount} checked` : ''}</span></div>{message.workspaceResults.error && <p>{message.workspaceResults.error}</p>}{message.workspaceResults.truncated && <p>Search reached its safe file limit. Narrow your request for more results.</p>}{message.workspaceResults.items.length === 0 && !message.workspaceResults.error && <p>No matching items were found.</p>}{message.workspaceResults.items.map((item, index) => <article className="chat-workspace-result" key={`${item.path}-${index}`}><span aria-hidden="true">{item.kind === 'folder' ? '▸' : '•'}</span><div><strong>{item.name}</strong><code>{item.path}</code>{item.excerpt && <pre>{item.excerpt}</pre>}</div><button type="button" disabled={!message.workspaceSearchTaskId || openingPath !== null} onClick={() => void openWorkspaceFile(message, item.path)}>{openingPath === item.path ? 'Opening…' : 'Open'}</button></article>)}</div>}
                    {message.role === 'assistant' && message.actionProposal && <section className={`chat-action-proposal is-${message.actionProposal.status}`} aria-label="Computer action approval">
                      <div><span className="chat-action-kicker">COMPUTER ACTION · REVIEW BEFORE RUNNING</span><h3>{message.actionProposal.label}</h3>{message.actionProposal.reason && <p>{message.actionProposal.reason}</p>}
                        {message.actionProposal.targetPath && <div><b>Target</b><code>{message.actionProposal.targetPath}</code></div>}
                        {message.actionProposal.destinationPath && <div><b>Destination</b><code>{message.actionProposal.destinationPath}</code></div>}
                        {message.actionProposal.name && <div><b>Name / application</b><code>{message.actionProposal.name}</code></div>}
                        {message.actionProposal.commandKey && <div><b>Command</b><code>{message.actionProposal.commandKey}</code></div>}
                        {message.actionProposal.status === 'awaiting_approval' ? <div className="chat-action-approval-buttons"><button type="button" disabled={decidingAction !== null} onClick={() => void decideComputerAction(message, false)}>Cancel</button><button type="button" disabled={decidingAction !== null} onClick={() => void decideComputerAction(message, true)}>{decidingAction === message.actionProposal.actionId ? 'Working…' : 'Approve and run'}</button></div> : <p role="status">{message.actionProposal.status === 'executing' ? 'Running on your computer…' : message.actionProposal.status === 'completed' ? 'Completed' : message.actionProposal.status === 'cancelled' ? 'Cancelled. No action was run.' : 'Could not complete this action.'}</p>}
                        {message.actionProposal.result?.message && <p>{message.actionProposal.result.message}</p>}
                        {message.actionProposal.result?.path && <code>{message.actionProposal.result.path}</code>}
                        {message.actionProposal.result?.command && <code>{message.actionProposal.result.command.join(' ')}</code>}
                        {message.actionProposal.result?.output && <pre>{message.actionProposal.result.output}</pre>}
                      </div>
                    </section>}
                    {message.role === 'assistant' && <>
                      {!message.diagnosis && !message.actionProposal && !message.workspaceResults && <div className="chat-confidence">Confidence: <b>{message.confidenceLevel ?? 'Undetermined'}</b></div>}
                      {(message.checkedItems.length > 0 || message.uncheckedItems.length > 0) && <details className="chat-evidence"><summary>What was checked</summary><div className="chat-evidence-columns"><div><b>Checked</b>{message.checkedItems.length ? <ul>{message.checkedItems.map((item, i) => <li key={`${i}-${item}`}>{item}</li>)}</ul> : <span>No checks recorded.</span>}</div><div><b>Not checked</b>{message.uncheckedItems.length ? <ul>{message.uncheckedItems.map((item, i) => <li key={`${i}-${item}`}>{item}</li>)}</ul> : <span>Nothing pending.</span>}</div></div></details>}
                      <div className="chat-message-links">{message.suggestedDiagnosticSessionId && <Link to={`/diagnostics/${message.suggestedDiagnosticSessionId}`}>Open check details</Link>}{message.suggestedProposalId && <Link to={`/repairs/${message.suggestedProposalId}`}>Review repair suggestion</Link>}</div>
                    </>}
                  </div>
                </article>
              ))}
              {sending && <article className="chat-message chat-user"><span className="chat-avatar">You</span><div className="chat-message-body"><strong>You</strong><FormattedAnswer text={content} /></div></article>}
              {sending && <article className="chat-message chat-assistant chat-streaming-message"><TechnicianMark /><div className="chat-message-body"><strong>Smart Technician</strong>{streamingContent ? <FormattedAnswer text={streamingContent} /> : <div className="chat-thinking"><span className="chat-generating-dots" aria-label="Generating response"><i /><i /><i /></span><span>Thinking through your question...</span></div>}{streamingContent && <span className="chat-stream-cursor" aria-hidden="true" />}</div></article>}
            </div>
          )}
        </div>

        {sessionId && (
          <div className="chat-composer-stack">
            {showActions && <div className="chat-action-menu" role="menu"><button type="button" onClick={() => void requestDiagnostic()}><QuickIcon kind="check" />Run a quick check</button><Link to="/diagnostics"><QuickIcon kind="clock" />View checks</Link><Link to="/history/software-updates"><QuickIcon kind="spark" />Review software history</Link></div>}
            <form className="chat-composer chat-composer-modern" onSubmit={(event) => void send(event)}>
              <button type="button" className={`chat-add-button${showActions ? ' active' : ''}`} aria-label="More actions" aria-expanded={showActions} onClick={() => setShowActions((open) => !open)}><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m21.4 11.1-8.5 8.5a5.5 5.5 0 0 1-7.8-7.8l9.2-9.2a3.7 3.7 0 0 1 5.2 5.2l-9.2 9.2a1.9 1.9 0 0 1-2.6-2.6l8.5-8.5" /></svg></button>
              <textarea ref={composerRef} aria-label="Describe your issue" placeholder="Describe your issue..." rows={1} maxLength={2000} value={content} onChange={(event) => setContent(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} />
              <button type="submit" className="chat-send-button" disabled={sending || !content.trim()} aria-label="Send message" title="Send message"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14" /><path d="m13 5 7 7-7 7" /></svg></button>
            </form>
          </div>
        )}

        <aside className="chat-pc-status" aria-label="Computer status">
          <div className="chat-pc-status-heading"><span className="chat-pc-icon"><WorkspaceIcon name="computer" /></span><div><h2>Computer status</h2><small>{linkedDevice?.deviceName ?? 'My PC'}</small></div></div>
          <p className={`chat-pc-connection ${linkedDevice?.connectionState ?? 'offline'}`}><i aria-hidden="true" />{hasLinkedDevice ? (linkedDevice?.connectionState === 'online' ? 'Connected' : linkedDevice?.connectionState === 'stale' ? 'Connection may be out of date' : 'Offline') : 'Not connected'}</p>
          <p className="chat-pc-sync">Last synced: {lastSync}</p>
          <div className="chat-pc-metrics" aria-label="Latest readings">
            <div><span>CPU</span><b>{homeMetric?.cpuPercent != null ? `${homeMetric.cpuPercent}%` : 'Unavailable'}</b></div>
            <div><span>Memory</span><b>{homeMetric?.ramPercent != null ? `${homeMetric.ramPercent}%` : 'Unavailable'}</b></div>
            <div><span>Storage</span><b>{homeMetric?.storageFreeGb != null ? `${homeMetric.storageFreeGb} GB free` : 'Unavailable'}</b></div>
          </div>
          <small className="chat-pc-measured">{measurementTime}{homeMetric?.isStale ? ' · May be out of date' : ''}</small>
          <Link to="/metrics" className="chat-pc-details">View computer details <span aria-hidden="true">→</span></Link>
        </aside>
      </div>

      <div className="chat-privacy-note"><WorkspaceIcon name="checks" /><span>Repairs are only made with your approval.</span></div>
      {import.meta.env.VITE_USE_MOCKS === 'true' && <small className="mock-notice">Development replies are marked MOCK_FIXTURE.</small>}
    </section>
  );
}
