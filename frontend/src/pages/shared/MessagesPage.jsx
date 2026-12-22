import { useCallback, useEffect, useRef, useState } from 'react';
import { Send, MessageSquare, UserCircle, Paperclip, FileText, Download, Search } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Button, Card, PageHeader } from '../../components/ui';
import { formatDateTimeIST } from '../../utils/format';

export default function MessagesPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [contacts, setContacts] = useState([]);
  const [active, setActive] = useState(null);
  const [messages, setMessages] = useState([]);
  const [body, setBody] = useState('');
  const [search, setSearch] = useState('');
  const [sending, setSending] = useState(false);
  const fileRef = useRef(null);
  const token = localStorage.getItem('rajevo_token') || sessionStorage.getItem('rajevo_token') || '';

  const loadContacts = useCallback(async () => {
    try {
      const { data } = await api.get('/api/messages/contacts');
      setContacts(data);
    } catch (e) {
      toast.error(e.friendlyMessage);
    }
  }, [toast]);

  const loadConversation = useCallback(async (contactId) => {
    try {
      const { data } = await api.get(`/api/messages/conversation/${contactId}`);
      setMessages(data);
      loadContacts();
    } catch (e) {
      toast.error(e.friendlyMessage);
    }
  }, [loadContacts, toast]);

  useEffect(() => {
    loadContacts();
  }, [loadContacts]);

  // WebSocket real-time push
  useEffect(() => {
    if (!token) return;
    const proto = window.location.protocol === 'https:' ? 'wss' : 'ws';
    const ws = new WebSocket(`${proto}://${window.location.host}/api/messages/ws?token=${encodeURIComponent(token)}`);
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === 'new_message') {
          loadContacts();
          if (active && msg.message.sender_user_id === active.id) {
            loadConversation(active.id);
          }
        }
      } catch {
        // ignore malformed frame
      }
    };
    return () => ws.close();
  }, [token, active, loadContacts, loadConversation]);

  useEffect(() => {
    if (!active) return;
    loadConversation(active.id);
    const timer = setInterval(() => loadConversation(active.id), 8000);
    return () => clearInterval(timer);
  }, [active, loadConversation]);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!body.trim() || !active) return;
    setSending(true);
    try {
      await api.post('/api/messages/send', { receiver_user_id: active.id, body: body.trim() });
      setBody('');
      loadConversation(active.id);
    } catch (err) {
      toast.error(err.friendlyMessage);
    } finally {
      setSending(false);
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file || !active) return;
    const fd = new FormData();
    fd.append('receiver_user_id', String(active.id));
    fd.append('body', body.trim());
    fd.append('file', file);
    setSending(true);
    try {
      await api.post('/api/messages/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      setBody('');
      toast.success(`Sent ${file.name}`);
      loadConversation(active.id);
    } catch (err) {
      toast.error(err.friendlyMessage);
    } finally {
      setSending(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const filteredContacts = contacts.filter((c) => {
    if (!search.trim()) return true;
    const q = search.trim().toLowerCase();
    return c.full_name.toLowerCase().includes(q) || c.email.toLowerCase().includes(q) || (c.designation || '').toLowerCase().includes(q);
  });

  const attUrl = (url) => `${url}?token=${encodeURIComponent(token)}`;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Internal Messages"
        subtitle={
          user?.role === 'ADMIN'
            ? 'Real-time text, photo, video & PDF messaging with Managers'
            : 'Real-time messaging with Admin and fellow Managers'
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 min-h-[540px]">
        <Card className="p-3 space-y-2 overflow-y-auto max-h-[580px]">
          <div className="relative px-1">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search contacts…"
              className="w-full rounded-xl border border-slate-200 pl-8 pr-3 py-1.5 text-xs bg-slate-50"
            />
          </div>
          {filteredContacts.map((c) => (
            <button
              key={c.id}
              onClick={() => setActive(c)}
              className={`w-full text-left flex items-center gap-3 p-3 rounded-xl transition ${
                active?.id === c.id ? 'bg-brand-50 border border-brand-200' : 'hover:bg-slate-50 border border-transparent'
              }`}
            >
              <div className="relative shrink-0">
                {c.avatar_url ? (
                  <img src={c.avatar_url} alt={c.full_name} className="w-9 h-9 rounded-full object-cover border border-slate-200" />
                ) : (
                  <div className="w-9 h-9 rounded-full bg-slate-100 text-slate-600 flex items-center justify-center">
                    <UserCircle className="w-5 h-5" />
                  </div>
                )}
                <span className={`absolute bottom-0 right-0 w-2.5 h-2.5 rounded-full border-2 border-white ${c.online ? 'bg-emerald-500' : 'bg-slate-300'}`} />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-bold text-slate-900 truncate">{c.full_name}</p>
                  {c.unread_count > 0 && (
                    <span className="text-[10px] font-bold bg-brand-600 text-white px-1.5 py-0.5 rounded-full">{c.unread_count}</span>
                  )}
                </div>
                <p className="text-[10px] text-brand-700 font-medium truncate">{c.role} • {c.designation || 'Staff'}</p>
                <p className="text-[11px] text-slate-500 truncate">{c.last_message || c.email}</p>
              </div>
            </button>
          ))}
        </Card>

        <Card className="lg:col-span-2 flex flex-col max-h-[580px]">
          {!active ? (
            <div className="flex-1 flex flex-col items-center justify-center text-slate-400 p-8 text-center">
              <MessageSquare className="w-10 h-10 mb-2 opacity-60" />
              <p className="text-sm font-semibold text-slate-700">Select a conversation</p>
              <p className="text-xs text-slate-500 mt-1">Send text messages, photos, videos, PDFs, and documents securely.</p>
            </div>
          ) : (
            <>
              <div className="px-5 py-3.5 border-b border-slate-200 flex items-center gap-3">
                {active.avatar_url ? (
                  <img src={active.avatar_url} alt={active.full_name} className="w-9 h-9 rounded-full object-cover border" />
                ) : (
                  <div className="w-9 h-9 rounded-full bg-slate-100 text-slate-600 flex items-center justify-center"><UserCircle className="w-5 h-5" /></div>
                )}
                <div>
                  <p className="text-sm font-bold text-slate-900">{active.full_name}</p>
                  <p className="text-[11px] text-slate-500">{active.role} • {active.email} • {active.online ? 'Online' : 'Offline'}</p>
                </div>
              </div>
              <div className="flex-1 overflow-y-auto p-5 space-y-3 bg-slate-50/50">
                {messages.length === 0 ? (
                  <p className="text-xs text-slate-400 text-center py-8">No messages yet. Start the conversation below.</p>
                ) : (
                  messages.map((m) => (
                    <div key={m.id} className={`flex ${m.is_mine ? 'justify-end' : 'justify-start'}`}>
                      <div
                        className={`max-w-[78%] rounded-2xl px-4 py-2.5 text-xs shadow-sm space-y-2 ${
                          m.is_mine ? 'bg-brand-600 text-white rounded-br-sm' : 'bg-white border border-slate-200 text-slate-800 rounded-bl-sm'
                        }`}
                      >
                        {m.attachment_url && m.attachment_type === 'IMAGE' && (
                          <img src={attUrl(m.attachment_url)} alt={m.attachment_name} className="rounded-xl max-h-60 object-cover border border-white/20" />
                        )}
                        {m.attachment_url && m.attachment_type === 'VIDEO' && (
                          <video controls src={attUrl(m.attachment_url)} className="rounded-xl max-h-60 w-full bg-black" />
                        )}
                        {m.attachment_url && (m.attachment_type === 'PDF' || m.attachment_type === 'DOCUMENT') && (
                          <a
                            href={attUrl(m.attachment_url)}
                            target="_blank"
                            rel="noopener noreferrer"
                            className={`flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold ${
                              m.is_mine ? 'bg-white/15 text-white' : 'bg-slate-100 text-slate-800'
                            }`}
                          >
                            <FileText className="w-4 h-4 shrink-0" />
                            <span className="truncate max-w-[180px]">{m.attachment_name}</span>
                            <Download className="w-3.5 h-3.5 shrink-0" />
                          </a>
                        )}
                        {m.body && <p className="whitespace-pre-wrap leading-relaxed">{m.body}</p>}
                        <p className={`text-[10px] ${m.is_mine ? 'text-blue-100' : 'text-slate-400'}`}>
                          {formatDateTimeIST(m.created_at)} {m.is_mine && (m.is_read ? '• Read' : '• Sent')}
                        </p>
                      </div>
                    </div>
                  ))
                )}
              </div>
              <form onSubmit={handleSend} className="p-3.5 border-t border-slate-200 bg-white flex items-center gap-2">
                <input ref={fileRef} type="file" onChange={handleFileUpload} className="hidden" accept="image/*,video/mp4,video/webm,.pdf,.doc,.docx,.txt,.csv,.xlsx" />
                <button
                  type="button"
                  onClick={() => fileRef.current?.click()}
                  disabled={sending}
                  className="p-2.5 rounded-xl border border-slate-300 text-slate-600 hover:bg-slate-50 transition"
                  title="Attach photo, video, PDF, or document (max 25 MB)"
                >
                  <Paperclip className="w-4 h-4" />
                </button>
                <input
                  value={body}
                  onChange={(e) => setBody(e.target.value)}
                  placeholder={`Message ${active.full_name}…`}
                  className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-brand-600 focus:outline-none"
                />
                <Button type="submit" disabled={sending || !body.trim()}>
                  <Send className="w-4 h-4" /> Send
                </Button>
              </form>
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
