import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  BarChart3,
  FileText,
  Loader2,
  LogOut,
  MessageSquareText,
  Send,
  ShieldCheck,
  Upload,
} from 'lucide-react';
import './styles.css';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:4000/api';

function apiRequest(path, options = {}) {
  const token = localStorage.getItem('enterprise_ai_token');

  // This helper applies JSON headers and JWT auth consistently to every API call.
  return fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  }).then(async (response) => {
    const text = await response.text();
    const data = text ? JSON.parse(text) : {};

    if (!response.ok) {
      throw new Error(data.message || 'Request failed');
    }

    return data;
  });
}

function App() {
  const [session, setSession] = useState(() => {
    const token = localStorage.getItem('enterprise_ai_token');
    const user = localStorage.getItem('enterprise_ai_user');
    return token && user ? { token, user: JSON.parse(user) } : null;
  });

  const [documents, setDocuments] = useState([]);
  const [stats, setStats] = useState(null);
  const [recentDocuments, setRecentDocuments] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [messages, setMessages] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [selectedDocumentId, setSelectedDocumentId] = useState('');
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState('');

  const authenticated = Boolean(session?.token);

  async function refreshWorkspace() {
    if (!authenticated) return;

    // Load the dashboard panels in parallel because none depends on another.
    const [documentData, dashboardData, conversationData] = await Promise.all([
      apiRequest('/documents'),
      apiRequest('/dashboard/stats'),
      apiRequest('/conversations'),
    ]);

    setDocuments(documentData.documents);
    setStats(dashboardData.stats);
    setRecentDocuments(dashboardData.recentDocuments);
    setConversations(conversationData.conversations);
  }

  useEffect(() => {
    refreshWorkspace().catch((error) => setNotice(error.message));
  }, [authenticated]);

  async function handleSession(nextSession) {
    localStorage.setItem('enterprise_ai_token', nextSession.token);
    localStorage.setItem('enterprise_ai_user', JSON.stringify(nextSession.user));
    setSession(nextSession);
  }

  function logout() {
    localStorage.removeItem('enterprise_ai_token');
    localStorage.removeItem('enterprise_ai_user');
    setSession(null);
    setDocuments([]);
    setStats(null);
    setMessages([]);
    setConversations([]);
    setActiveConversationId(null);
    setSelectedDocumentId('');
  }

  async function uploadDocument(file) {
    const form = new FormData();
    form.append('file', file);
    setLoading(true);
    setNotice('Extracting document text...');

    try {
      await apiRequest('/documents/upload', { method: 'POST', body: form });
      setNotice('Document uploaded and processed.');
      await refreshWorkspace();
    } catch (error) {
      setNotice(error.message);
    } finally {
      setLoading(false);
    }
  }

  async function askQuestion(question) {
    setLoading(true);
    setNotice('');

    try {
      // The backend persists both sides of the chat and returns the active conversation id.
      const data = await apiRequest('/chat', {
        method: 'POST',
        body: JSON.stringify({
          question,
          conversationId: activeConversationId,
          documentId: selectedDocumentId || undefined,
        }),
      });

      setActiveConversationId(data.conversationId);
      setMessages((current) => [
        ...current,
        { role: 'user', content: question },
        { role: 'assistant', content: data.answer },
      ]);
      await refreshWorkspace();
    } catch (error) {
      setNotice(error.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadConversation(conversationId) {
    const data = await apiRequest(`/conversations/${conversationId}/messages`);
    setActiveConversationId(conversationId);
    setMessages(data.messages);
  }

  if (!authenticated) {
    return <AuthScreen onSession={handleSession} />;
  }

  return (
    <div className="min-h-screen bg-panel text-ink">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-lg bg-accent text-white">
              <ShieldCheck size={21} aria-hidden="true" />
            </div>
            <div>
              <p className="text-sm text-slate-500">Enterprise AI</p>
              <h1 className="text-lg font-semibold">Document Assistant</h1>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-slate-600 sm:inline">{session.user.name}</span>
            <button className="icon-button" onClick={logout} title="Sign out" aria-label="Sign out">
              <LogOut size={18} />
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl gap-5 px-4 py-5 sm:px-6 lg:grid-cols-[320px_1fr] lg:px-8">
        <aside className="space-y-5">
          <Dashboard stats={stats} />
          <Uploader loading={loading} onUpload={uploadDocument} />
          <ConversationList
            conversations={conversations}
            activeConversationId={activeConversationId}
            onSelect={loadConversation}
          />
        </aside>

        <section className="grid gap-5 xl:grid-cols-[1fr_380px]">
          <ChatPanel
            documents={documents}
            messages={messages}
            loading={loading}
            onAsk={askQuestion}
            notice={notice}
            selectedDocumentId={selectedDocumentId}
            onSelectDocument={setSelectedDocumentId}
          />
          <DocumentPanel documents={documents} recentDocuments={recentDocuments} />
        </section>
      </main>
    </div>
  );
}

function AuthScreen({ onSession }) {
  const [mode, setMode] = useState('login');
  const [form, setForm] = useState({ name: '', email: '', password: '' });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setLoading(true);
    setError('');

    try {
      const payload = mode === 'register' ? form : { email: form.email, password: form.password };
      const data = await apiRequest(`/auth/${mode}`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      onSession(data);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center bg-panel px-4 py-8">
      <form className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-sm" onSubmit={submit}>
        <div className="mb-6 flex items-center gap-3">
          <div className="grid h-11 w-11 place-items-center rounded-lg bg-accent text-white">
            <ShieldCheck size={22} aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-semibold">Document Assistant</h1>
            <p className="text-sm text-slate-500">Sign in to manage your document workspace.</p>
          </div>
        </div>

        <div className="mb-5 grid grid-cols-2 rounded-lg bg-slate-100 p-1">
          <button type="button" className={tabClass(mode === 'login')} onClick={() => setMode('login')}>
            Login
          </button>
          <button type="button" className={tabClass(mode === 'register')} onClick={() => setMode('register')}>
            Register
          </button>
        </div>

        {mode === 'register' && (
          <label className="field-label">
            Name
            <input className="field-input" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
          </label>
        )}

        <label className="field-label">
          Email
          <input
            className="field-input"
            type="email"
            value={form.email}
            onChange={(event) => setForm({ ...form, email: event.target.value })}
          />
        </label>

        <label className="field-label">
          Password
          <input
            className="field-input"
            type="password"
            value={form.password}
            onChange={(event) => setForm({ ...form, password: event.target.value })}
          />
        </label>

        {error && <p className="mb-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

        <button className="primary-button w-full" disabled={loading}>
          {loading ? <Loader2 className="animate-spin" size={18} /> : null}
          {mode === 'login' ? 'Sign in' : 'Create account'}
        </button>
      </form>
    </main>
  );
}

function Dashboard({ stats }) {
  const items = useMemo(
    () => [
      { label: 'Documents', value: stats?.document_count || 0, icon: FileText },
      { label: 'Conversations', value: stats?.conversation_count || 0, icon: MessageSquareText },
      { label: 'Messages', value: stats?.message_count || 0, icon: BarChart3 },
      { label: 'Storage', value: formatBytes(stats?.storage_bytes || 0), icon: Upload },
    ],
    [stats]
  );

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">Usage</h2>
      <div className="grid grid-cols-2 gap-3">
        {items.map((item) => (
          <div key={item.label} className="rounded-md border border-slate-100 p-3">
            <item.icon className="mb-2 text-accent" size={18} aria-hidden="true" />
            <p className="text-lg font-semibold">{item.value}</p>
            <p className="text-xs text-slate-500">{item.label}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

function Uploader({ loading, onUpload }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">Upload</h2>
      <label className="grid cursor-pointer place-items-center rounded-lg border border-dashed border-slate-300 px-4 py-8 text-center hover:border-accent">
        <Upload className="mb-2 text-accent" size={24} aria-hidden="true" />
        <span className="text-sm font-medium">PDF, Word, Excel, or TXT</span>
        <span className="mt-1 text-xs text-slate-500">Up to 25 MB</span>
        <input
          className="sr-only"
          type="file"
          accept=".pdf,.docx,.xlsx,.txt"
          disabled={loading}
          onChange={(event) => event.target.files?.[0] && onUpload(event.target.files[0])}
        />
      </label>
    </section>
  );
}

function ConversationList({ conversations, activeConversationId, onSelect }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">History</h2>
      <div className="space-y-2">
        {conversations.length === 0 && <p className="text-sm text-slate-500">No conversations yet.</p>}
        {conversations.map((conversation) => (
          <button
            key={conversation.id}
            className={`w-full rounded-md px-3 py-2 text-left text-sm ${
              conversation.id === activeConversationId ? 'bg-accent text-white' : 'bg-slate-50 hover:bg-slate-100'
            }`}
            onClick={() => onSelect(conversation.id)}
          >
            {conversation.title}
          </button>
        ))}
      </div>
    </section>
  );
}

function ChatPanel({ documents, messages, loading, onAsk, notice, selectedDocumentId, onSelectDocument }) {
  const [question, setQuestion] = useState('');

  function submit(event) {
    event.preventDefault();

    if (!question.trim()) return;

    onAsk(question.trim());
    setQuestion('');
  }

  return (
    <section className="flex min-h-[720px] flex-col rounded-lg border border-slate-200 bg-white">
      <div className="border-b border-slate-200 p-4">
        <h2 className="text-lg font-semibold">AI Chat</h2>
        <p className="text-sm text-slate-500">{documents.length} processed documents available for answers.</p>
        <label className="mt-3 block text-sm font-medium text-slate-700">
          Document to query
          <select
            className="field-input"
            value={selectedDocumentId}
            onChange={(event) => onSelectDocument(event.target.value)}
          >
            <option value="">All documents</option>
            {documents.map((document) => (
              <option key={document.id} value={document.id}>
                {document.original_name}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {messages.length === 0 && (
          <div className="rounded-lg bg-slate-50 p-4 text-sm text-slate-600">
            Ask a question about uploaded policies, contracts, spreadsheets, reports, or notes.
          </div>
        )}
        {messages.map((message, index) => (
          <div key={`${message.role}-${index}`} className={message.role === 'user' ? 'text-right' : 'text-left'}>
            <div className={`inline-block max-w-[85%] rounded-lg px-4 py-3 text-sm ${message.role === 'user' ? 'bg-accent text-white' : 'bg-slate-100 text-ink'}`}>
              {message.content}
            </div>
          </div>
        ))}
      </div>

      {notice && <p className="border-t border-slate-200 px-4 py-2 text-sm text-slate-600">{notice}</p>}

      <form className="flex gap-2 border-t border-slate-200 p-4" onSubmit={submit}>
        <input
          className="field-input mb-0"
          placeholder="Ask about your uploaded documents..."
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
        />
        <button className="primary-button shrink-0" disabled={loading || !question.trim()}>
          {loading ? <Loader2 className="animate-spin" size={18} /> : <Send size={18} />}
          Send
        </button>
      </form>
    </section>
  );
}

function DocumentPanel({ documents, recentDocuments }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="mb-3 text-lg font-semibold">Documents</h2>
      <div className="space-y-3">
        {documents.length === 0 && <p className="text-sm text-slate-500">Upload your first document to begin.</p>}
        {documents.map((document) => (
          <article key={document.id} className="rounded-md border border-slate-100 p-3">
            <div className="flex items-start gap-3">
              <FileText className="mt-1 text-action" size={18} aria-hidden="true" />
              <div className="min-w-0">
                <h3 className="truncate text-sm font-semibold">{document.original_name}</h3>
                <p className="text-xs text-slate-500">{formatBytes(document.file_size)} - {document.status}</p>
              </div>
            </div>
          </article>
        ))}
      </div>

      <h3 className="mb-2 mt-6 text-sm font-semibold uppercase tracking-wide text-slate-500">Recent</h3>
      <div className="space-y-2">
        {recentDocuments.map((document) => (
          <p key={`${document.original_name}-${document.created_at}`} className="truncate text-sm text-slate-600">
            {document.original_name}
          </p>
        ))}
      </div>
    </section>
  );
}

function tabClass(active) {
  return `rounded-md px-3 py-2 text-sm font-medium ${active ? 'bg-white text-ink shadow-sm' : 'text-slate-500'}`;
}

function formatBytes(value) {
  const number = Number(value);

  if (!number) return '0 B';

  const units = ['B', 'KB', 'MB', 'GB'];
  const index = Math.min(Math.floor(Math.log(number) / Math.log(1024)), units.length - 1);
  return `${(number / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

createRoot(document.getElementById('root')).render(<App />);
