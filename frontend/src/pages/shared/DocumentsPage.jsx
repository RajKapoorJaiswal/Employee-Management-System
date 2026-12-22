import { useCallback, useEffect, useState } from 'react';
import {
  Plus, Search, Download, History, CheckCircle2, XCircle, Archive, RotateCcw, Upload, Eye, Pencil,
} from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import {
  Badge, Button, Card, EmptyState, Input, LoadingRows, Modal, PageHeader, Select, StatCard, TableWrap, Textarea,
} from '../../components/ui';
import { formatDateTimeIST } from '../../utils/format';

const fmtDDMMYYYY = (val) => {
  if (!val) return '—';
  const d = new Date(val);
  if (Number.isNaN(d.getTime())) return String(val).slice(0, 10);
  const dd = String(d.getDate()).padStart(2, '0');
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const yyyy = d.getFullYear();
  return `${dd}-${mm}-${yyyy}`;
};

const VERIFY_BADGE = { VERIFIED: 'success', PENDING_REVIEW: 'warning', REJECTED: 'danger' };
const EXPIRY_BADGE = { VALID: 'success', EXPIRING_SOON: 'warning', EXPIRED: 'danger', NO_EXPIRY: 'default' };
const CONF_BADGE = { GENERAL: 'default', RESTRICTED: 'info', HIGHLY_CONFIDENTIAL: 'danger' };

const DOC_TYPE_SUGGESTIONS = {
  PERSONAL: ['Aadhaar Card', 'PAN Card', 'Passport', 'Voter ID', 'Driving Licence', 'Other Identity Document'],
  EDUCATION: ['10th Marksheet', '12th Marksheet', 'Diploma Certificate', 'Degree Certificate', 'Postgraduate Certificate', 'Other Education Document'],
  EMPLOYMENT: ['Resume', 'Offer Letter', 'Appointment Letter', 'Employment Agreement', 'Experience Certificate', 'Relieving Letter', 'Salary Certificate', 'Other Employment Document'],
  TRAINING: ['Training Certificate', 'Professional Certification', 'Course Completion Certificate', 'Other Training Document'],
  COMPANY: ['Company Agreement', 'Policy Acknowledgement', 'Company-issued Letter', 'Other Document'],
};

export default function DocumentsPage() {
  const { user, hasPermission } = useAuth();
  const toast = useToast();
  const isAdmin = user?.role === 'ADMIN';
  const canUpload = isAdmin || hasPermission('documents.upload');
  const canReplace = isAdmin || hasPermission('documents.replace');
  const canVerify = isAdmin || hasPermission('documents.verify');
  const canViewHistory = isAdmin || hasPermission('documents.view_history');
  const canEditMeta = isAdmin || hasPermission('documents.edit_metadata');

  const [tab, setTab] = useState('all');
  const [dash, setDash] = useState(null);
  const [docs, setDocs] = useState([]);
  const [categories, setCategories] = useState([]);
  const [activity, setActivity] = useState([]);
  const [loading, setLoading] = useState(true);

  const [search, setSearch] = useState('');
  const [catFilter, setCatFilter] = useState('');
  const [verFilter, setVerFilter] = useState('');
  const [expFilter, setExpFilter] = useState('');
  const [showArchived, setShowArchived] = useState(false);

  // Upload modal + live backend owner search
  const [uploadOpen, setUploadOpen] = useState(false);
  const [ownerQuery, setOwnerQuery] = useState('');
  const [ownerResults, setOwnerResults] = useState([]);
  const [selectedOwner, setSelectedOwner] = useState(null);
  const [uForm, setUForm] = useState({
    owner_type: 'EMPLOYEE',
    category: 'EMPLOYMENT', document_type: 'Resume', title: '', description: '',
    reference_number: '', confidentiality: 'RESTRICTED', issue_date: '', expiry_date: '',
  });
  const [uFile, setUFile] = useState(null);

  // Preview modal
  const [previewDoc, setPreviewDoc] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);

  // Edit metadata modal
  const [editDoc, setEditDoc] = useState(null);
  const [editForm, setEditForm] = useState({});

  const [replaceDoc, setReplaceDoc] = useState(null);
  const [replaceFile, setReplaceFile] = useState(null);
  const [replaceReason, setReplaceReason] = useState('');

  const [verifyDoc, setVerifyDoc] = useState(null);
  const [verifyStatus, setVerifyStatus] = useState('VERIFIED');
  const [verifyNote, setVerifyNote] = useState('');

  const [versionsDoc, setVersionsDoc] = useState(null);
  const [versions, setVersions] = useState([]);

  const [catOpen, setCatOpen] = useState(false);
  const [catForm, setCatForm] = useState({ code: '', name: '', description: '', default_confidentiality: 'RESTRICTED' });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const ownerParam = tab === 'employee' ? 'EMPLOYEE' : tab === 'workforce' ? 'WORKFORCE' : 'ALL';
      const reqs = [
        api.get('/api/documents/dashboard'),
        api.get('/api/documents', {
          params: {
            owner_type: ownerParam,
            category: catFilter || undefined,
            verification_status: verFilter || undefined,
            expiry_status: expFilter || undefined,
            include_archived: isAdmin && showArchived,
            search: search || undefined,
          },
        }),
        api.get('/api/documents/categories'),
      ];
      if (isAdmin) {
        reqs.push(api.get('/api/documents/activity').catch(() => ({ data: [] })));
      }
      const [dRes, lRes, cRes, aRes] = await Promise.all(reqs);
      setDash(dRes.data);
      setDocs(lRes.data || []);
      setCategories(cRes.data || []);
      if (aRes?.data) setActivity(aRes.data);
    } catch (e) { toast.error(e.friendlyMessage); }
    finally { setLoading(false); }
  }, [tab, catFilter, verFilter, expFilter, showArchived, search, isAdmin, toast]);

  useEffect(() => { load(); }, [load]);

  // Debounced server-side employee / workforce search for upload picker
  useEffect(() => {
    if (!uploadOpen) return;
    const timer = setTimeout(async () => {
      try {
        if (uForm.owner_type === 'EMPLOYEE') {
          const { data } = await api.get('/api/employees', { params: { search: ownerQuery || undefined, page_size: 12 } });
          setOwnerResults((data.items || []).map((e) => ({ id: e.id, code: e.employee_id, name: e.full_name, sub: e.department_name || 'Unassigned' })));
        } else {
          const { data } = await api.get('/api/workforce/workers', { params: { search: ownerQuery || undefined } });
          setOwnerResults((data || []).slice(0, 12).map((w) => ({ id: w.id, code: w.worker_id, name: w.full_name, sub: w.category_name })));
        }
      } catch { setOwnerResults([]); }
    }, 200);
    return () => clearTimeout(timer);
  }, [uploadOpen, uForm.owner_type, ownerQuery]);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!selectedOwner) {
      toast.error(`Please search and select a valid ${uForm.owner_type === 'EMPLOYEE' ? 'employee' : 'worker'}`);
      return;
    }
    if (!uFile) { toast.error('Please select a file to upload'); return; }
    const fd = new FormData();
    fd.append('file', uFile);
    fd.append('title', uForm.title);
    fd.append('category', uForm.category);
    fd.append('document_type', uForm.document_type);
    fd.append('description', uForm.description);
    fd.append('reference_number', uForm.reference_number);
    fd.append('confidentiality', uForm.confidentiality);
    if (uForm.owner_type === 'EMPLOYEE') fd.append('employee_id', String(selectedOwner.id));
    else fd.append('workforce_worker_id', String(selectedOwner.id));
    if (uForm.issue_date) fd.append('issue_date', uForm.issue_date);
    if (uForm.expiry_date) fd.append('expiry_date', uForm.expiry_date);
    try {
      await api.post('/api/documents/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      toast.success(`Document uploaded for ${selectedOwner.code} – ${selectedOwner.name}`);
      setUploadOpen(false);
      setSelectedOwner(null);
      setOwnerQuery('');
      setUFile(null);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const openPreview = async (d) => {
    try {
      const res = await api.get(`/api/documents/${d.id}/download`, { params: { inline: true }, responseType: 'blob' });
      const blobUrl = window.URL.createObjectURL(new Blob([res.data], { type: d.content_type || 'application/octet-stream' }));
      setPreviewDoc(d);
      setPreviewUrl(blobUrl);
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const closePreview = () => {
    if (previewUrl) window.URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    setPreviewDoc(null);
  };

  const handleDownload = async (d) => {
    try {
      const res = await api.get(`/api/documents/${d.id}/download`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = d.original_filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const openEditMeta = (d) => {
    setEditDoc(d);
    setEditForm({
      title: d.title || '',
      category: d.category || 'EMPLOYMENT',
      document_type: d.document_type || '',
      description: d.description || '',
      reference_number: d.reference_number || '',
      confidentiality: d.confidentiality || 'RESTRICTED',
      issue_date: d.issue_date || '',
      expiry_date: d.expiry_date || '',
    });
  };

  const handleSaveMeta = async (e) => {
    e.preventDefault();
    try {
      await api.put(`/api/documents/${editDoc.id}`, {
        ...editForm,
        issue_date: editForm.issue_date || null,
        expiry_date: editForm.expiry_date || null,
      });
      toast.success('Document metadata updated');
      setEditDoc(null);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleReplace = async (e) => {
    e.preventDefault();
    if (!replaceFile) return;
    const fd = new FormData();
    fd.append('file', replaceFile);
    fd.append('reason', replaceReason || 'Updated version');
    try {
      const { data } = await api.post(`/api/documents/${replaceDoc.id}/replace`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      toast.success(data.message);
      setReplaceDoc(null);
      setReplaceFile(null);
      setReplaceReason('');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleVerify = async (e) => {
    e.preventDefault();
    try {
      const { data } = await api.post(`/api/documents/${verifyDoc.id}/verify`, { status: verifyStatus, note: verifyNote || null });
      toast.success(data.message);
      setVerifyDoc(null);
      setVerifyNote('');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const openVersions = async (d) => {
    try {
      const { data } = await api.get(`/api/documents/${d.id}/versions`);
      setVersions(data);
      setVersionsDoc(d);
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleArchiveToggle = async (d) => {
    const endpoint = d.is_archived ? 'restore' : 'archive';
    try {
      await api.post(`/api/documents/${d.id}/${endpoint}`);
      toast.success(d.is_archived ? 'Document restored' : 'Document archived');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleCreateCat = async (e) => {
    e.preventDefault();
    try {
      await api.post('/api/documents/categories', catForm);
      toast.success('Document category created');
      setCatOpen(false);
      setCatForm({ code: '', name: '', description: '', default_confidentiality: 'RESTRICTED' });
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const todayDDMMYYYY = fmtDDMMYYYY(new Date());

  return (
    <div className="space-y-5">
      <PageHeader
        title="Employee & Workforce Documents"
        subtitle={isAdmin ? 'Company-wide secure document vault, live Employee/Worker ID search, preview, versioning & verification' : 'Authorized team member documents'}
        actions={
          canUpload && (
            <Button onClick={() => { setSelectedOwner(null); setOwnerQuery(''); setUploadOpen(true); }}>
              <Plus className="w-4 h-4" /> Upload Document
            </Button>
          )
        }
      />

      {dash && (
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5">
          <StatCard label="Total" value={dash.total} color="slate" />
          <StatCard label="Verified" value={dash.verified} color="emerald" />
          <StatCard label="Pending" value={dash.pending_verification} color="amber" />
          <StatCard label="Rejected" value={dash.rejected} color="rose" />
          <StatCard label="Expiring Soon" value={dash.expiring_soon} color="amber" />
          <StatCard label="Expired" value={dash.expired} color="rose" />
          <StatCard label="Archived" value={dash.archived} color="slate" />
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {[
          ['all', 'All Documents'],
          ['employee', 'Employee Documents'],
          ...(isAdmin ? [['workforce', 'Workforce Documents'], ['categories', 'Categories'], ['activity', 'Activity History']] : []),
        ].map(([k, lbl]) => (
          <button key={k} onClick={() => setTab(k)} className={`px-4 py-2 rounded-xl text-xs font-semibold border transition ${tab === k ? 'bg-brand-600 text-white border-brand-600' : 'bg-white text-slate-600 border-slate-200'}`}>
            {lbl}
          </button>
        ))}
      </div>

      {loading ? <Card><LoadingRows /></Card> : tab === 'categories' && isAdmin ? (
        <div className="space-y-4">
          <div className="flex justify-end"><Button onClick={() => setCatOpen(true)}><Plus className="w-4 h-4" /> New Category</Button></div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {categories.map((c) => (
              <Card key={c.id} className="p-4 text-xs space-y-1.5">
                <div className="flex justify-between"><b>{c.name}</b><Badge variant={CONF_BADGE[c.default_confidentiality]}>{c.default_confidentiality}</Badge></div>
                <p className="text-slate-500">{c.description || '—'}</p>
                <span className="font-mono text-slate-400">{c.code}</span>
              </Card>
            ))}
          </div>
        </div>
      ) : tab === 'activity' && isAdmin ? (
        <Card className="divide-y text-xs">
          {activity.map((a) => (
            <div key={a.id} className="p-3 flex justify-between gap-2">
              <div><b>{a.action}</b> • {a.actor_name} ({a.actor_role}) — {a.details}</div>
              <span className="text-slate-400 shrink-0">{formatDateTimeIST(a.created_at)}</span>
            </div>
          ))}
          {activity.length === 0 && <EmptyState title="No document activity yet" />}
        </Card>
      ) : (
        <Card>
          <div className="p-4 border-b flex flex-wrap gap-2.5 items-center">
            <div className="relative flex-1 min-w-[220px]">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search Document ID, Employee ID, name, or title..." className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 text-xs" />
            </div>
            <select value={catFilter} onChange={(e) => setCatFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white">
              <option value="">All Categories</option>
              {categories.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
            </select>
            <select value={verFilter} onChange={(e) => setVerFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white">
              <option value="">All Verification</option>
              <option value="VERIFIED">Verified</option><option value="PENDING_REVIEW">Pending Review</option><option value="REJECTED">Rejected</option>
            </select>
            <select value={expFilter} onChange={(e) => setExpFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white">
              <option value="">All Expiry</option>
              <option value="VALID">Valid</option><option value="EXPIRING_SOON">Expiring Soon</option><option value="EXPIRED">Expired</option><option value="NO_EXPIRY">No Expiry</option>
            </select>
            {isAdmin && (
              <label className="text-xs flex items-center gap-1.5 text-slate-600">
                <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} /> Archived
              </label>
            )}
          </div>

          {docs.length === 0 ? <EmptyState title="No documents found" /> : (
            <TableWrap>
              <table className="w-full text-left text-xs min-w-[1060px]">
                <thead className="bg-slate-50 border-b text-[11px] uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-3">Document ID</th>
                    <th className="px-3 py-3">Employee ID</th>
                    <th className="px-3 py-3">Employee Name</th>
                    <th className="px-3 py-3">Document Title</th>
                    <th className="px-3 py-3">Category</th>
                    <th className="px-3 py-3">Upload Date</th>
                    <th className="px-3 py-3">Expiry Date</th>
                    <th className="px-3 py-3">Uploaded By</th>
                    <th className="px-3 py-3">Verification Status</th>
                    <th className="px-3 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {docs.map((d) => (
                    <tr key={d.id} className={d.is_archived ? 'opacity-60' : 'hover:bg-slate-50/70'}>
                      <td className="px-3 py-3 font-mono font-semibold text-slate-600">{d.document_code || `DOC-${String(d.id).padStart(4, '0')}`}</td>
                      <td className="px-3 py-3 font-mono font-semibold text-brand-700">{d.owner_code}</td>
                      <td className="px-3 py-3 font-semibold">{d.owner_name}</td>
                      <td className="px-3 py-3"><b>{d.title}</b> <span className="text-slate-400">v{d.version_number}</span></td>
                      <td className="px-3 py-3">{d.category}<div className="text-[10px] text-slate-400">{d.document_type || '—'}</div></td>
                      <td className="px-3 py-3">{fmtDDMMYYYY(d.created_at)}</td>
                      <td className="px-3 py-3">{d.expiry_date ? fmtDDMMYYYY(d.expiry_date) : 'No Expiry'}{d.expiry_date && <div className="mt-0.5"><Badge variant={EXPIRY_BADGE[d.expiry_status]}>{d.expiry_status.replace('_', ' ')}</Badge></div>}</td>
                      <td className="px-3 py-3 text-slate-600">{d.uploaded_by_name}</td>
                      <td className="px-3 py-3"><Badge variant={VERIFY_BADGE[d.verification_status]}>{d.verification_status.replace('_', ' ')}</Badge></td>
                      <td className="px-3 py-3 text-right whitespace-nowrap space-x-2">
                        <button onClick={() => openPreview(d)} className="text-brand-600 font-semibold hover:underline inline-flex items-center gap-0.5"><Eye className="w-3.5 h-3.5" /> View</button>
                        <button onClick={() => handleDownload(d)} className="text-slate-700 font-semibold hover:underline inline-flex items-center gap-0.5"><Download className="w-3.5 h-3.5" /> Save</button>
                        {canEditMeta && <button onClick={() => openEditMeta(d)} className="text-slate-600 hover:underline inline-flex items-center gap-0.5"><Pencil className="w-3 h-3" /></button>}
                        {canViewHistory && <button onClick={() => openVersions(d)} className="text-slate-600 hover:underline inline-flex items-center gap-0.5"><History className="w-3.5 h-3.5" /></button>}
                        {canReplace && !d.is_archived && <button onClick={() => setReplaceDoc(d)} className="text-indigo-600 hover:underline inline-flex items-center gap-0.5"><Upload className="w-3.5 h-3.5" /></button>}
                        {canVerify && !d.is_archived && <button onClick={() => { setVerifyDoc(d); setVerifyStatus('VERIFIED'); setVerifyNote(''); }} className="text-emerald-700 hover:underline inline-flex items-center gap-0.5"><CheckCircle2 className="w-3.5 h-3.5" /></button>}
                        {isAdmin && <button onClick={() => handleArchiveToggle(d)} className="text-rose-600 hover:underline inline-flex items-center gap-0.5">{d.is_archived ? <RotateCcw className="w-3.5 h-3.5" /> : <Archive className="w-3.5 h-3.5" />}</button>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}
        </Card>
      )}

      {/* Upload Modal with Live Searchable Employee/Worker Picker */}
      <Modal open={uploadOpen} onClose={() => setUploadOpen(false)} title="Upload Secure Document" maxWidth="max-w-2xl">
        <form onSubmit={handleUpload} className="space-y-3 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {isAdmin && (
              <Select label="Owner Type" value={uForm.owner_type} onChange={(e) => { setUForm({ ...uForm, owner_type: e.target.value }); setSelectedOwner(null); setOwnerQuery(''); }}>
                <option value="EMPLOYEE">Regular Employee</option>
                <option value="WORKFORCE">Non-Department Worker</option>
              </Select>
            )}
            <Input label="Upload Date (Auto, System)" value={todayDDMMYYYY} disabled />
          </div>

          <div className="p-3 rounded-xl bg-slate-50 border space-y-2">
            <label className="block font-bold text-slate-700">Search & Select {uForm.owner_type === 'EMPLOYEE' ? 'Employee (ID or Name)' : 'Worker (ID or Name)'} *</label>
            {selectedOwner ? (
              <div className="flex items-center justify-between bg-white border border-emerald-200 rounded-xl p-2.5">
                <span><b className="font-mono text-brand-700">{selectedOwner.code}</b> – <b>{selectedOwner.name}</b> <span className="text-slate-400">({selectedOwner.sub})</span></span>
                <button type="button" onClick={() => setSelectedOwner(null)} className="text-rose-600 font-semibold hover:underline">Change</button>
              </div>
            ) : (
              <>
                <input
                  value={ownerQuery}
                  onChange={(e) => setOwnerQuery(e.target.value)}
                  placeholder="Type partial ID or full name..."
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 bg-white"
                />
                <div className="max-h-36 overflow-y-auto divide-y bg-white border rounded-xl">
                  {ownerResults.map((o) => (
                    <button key={o.id} type="button" onClick={() => setSelectedOwner(o)} className="w-full text-left px-3 py-2 hover:bg-brand-50 flex justify-between">
                      <span><b className="font-mono text-brand-700">{o.code}</b> – {o.name}</span>
                      <span className="text-slate-400">{o.sub}</span>
                    </button>
                  ))}
                  {ownerResults.length === 0 && <p className="p-3 text-center text-slate-400">No matching records found.</p>}
                </div>
              </>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Select label="Category" value={uForm.category} onChange={(e) => {
              const cat = e.target.value;
              const sug = DOC_TYPE_SUGGESTIONS[cat]?.[0] || '';
              setUForm({ ...uForm, category: cat, document_type: sug });
            }}>
              {categories.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
            </Select>
            <Input label="Document Type" list="doc-type-suggestions" value={uForm.document_type} onChange={(e) => setUForm({ ...uForm, document_type: e.target.value })} />
            <datalist id="doc-type-suggestions">
              {(DOC_TYPE_SUGGESTIONS[uForm.category] || []).map((t) => <option key={t} value={t} />)}
            </datalist>
            <Input label="Title *" required value={uForm.title} onChange={(e) => setUForm({ ...uForm, title: e.target.value })} />
            <Select label="Confidentiality" value={uForm.confidentiality} onChange={(e) => setUForm({ ...uForm, confidentiality: e.target.value })}>
              <option value="GENERAL">General</option><option value="RESTRICTED">Restricted</option><option value="HIGHLY_CONFIDENTIAL">Highly Confidential (Admin-only)</option>
            </Select>
            <Input label="Issue Date" type="date" value={uForm.issue_date} onChange={(e) => setUForm({ ...uForm, issue_date: e.target.value })} />
            <Input label="Expiry Date (optional)" type="date" value={uForm.expiry_date} onChange={(e) => setUForm({ ...uForm, expiry_date: e.target.value })} />
          </div>
          <Input label="Reference Number (optional)" value={uForm.reference_number} onChange={(e) => setUForm({ ...uForm, reference_number: e.target.value })} />
          <Input label="File (PDF, DOC/DOCX, XLS/XLSX, JPG/PNG/WEBP, max 15 MB) *" type="file" required accept=".pdf,.doc,.docx,.xls,.xlsx,.jpg,.jpeg,.png,.webp" onChange={(e) => setUFile(e.target.files?.[0] || null)} />
          <Textarea label="Description / Remarks" value={uForm.description} onChange={(e) => setUForm({ ...uForm, description: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setUploadOpen(false)}>Cancel</Button>
            <Button type="submit">Upload Document</Button>
          </div>
        </form>
      </Modal>

      {/* In-App Preview Modal */}
      <Modal open={!!previewDoc} onClose={closePreview} title={previewDoc ? `${previewDoc.title} (${previewDoc.owner_code})` : ''} maxWidth="max-w-4xl">
        {previewDoc && previewUrl && (
          <div className="space-y-3 text-xs">
            <div className="flex justify-between items-center text-slate-600">
              <span>Uploaded: {fmtDDMMYYYY(previewDoc.created_at)} • v{previewDoc.version_number}</span>
              <Button size="sm" variant="secondary" onClick={() => handleDownload(previewDoc)}><Download className="w-3.5 h-3.5" /> Download Original</Button>
            </div>
            {(previewDoc.content_type || '').includes('pdf') ? (
              <iframe title={previewDoc.title} src={previewUrl} className="w-full h-[65vh] border rounded-xl" />
            ) : (previewDoc.content_type || '').startsWith('image/') ? (
              <div className="flex justify-center bg-slate-50 border rounded-xl p-4">
                <img src={previewUrl} alt={previewDoc.title} className="max-h-[65vh] object-contain rounded" />
              </div>
            ) : (
              <div className="p-8 text-center bg-slate-50 border rounded-xl text-slate-600">
                Inline preview is not available for this file format ({previewDoc.original_filename}). Click <b>Download Original</b> to open it.
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Edit Metadata Modal */}
      <Modal open={!!editDoc} onClose={() => setEditDoc(null)} title={`Edit Metadata — ${editDoc?.title || ''}`}>
        <form onSubmit={handleSaveMeta} className="space-y-3 text-xs">
          <Input label="Title *" required value={editForm.title || ''} onChange={(e) => setEditForm({ ...editForm, title: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <Select label="Category" value={editForm.category || ''} onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}>
              {categories.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
            </Select>
            <Input label="Document Type" value={editForm.document_type || ''} onChange={(e) => setEditForm({ ...editForm, document_type: e.target.value })} />
            <Input label="Issue Date" type="date" value={editForm.issue_date || ''} onChange={(e) => setEditForm({ ...editForm, issue_date: e.target.value })} />
            <Input label="Expiry Date" type="date" value={editForm.expiry_date || ''} onChange={(e) => setEditForm({ ...editForm, expiry_date: e.target.value })} />
          </div>
          {isAdmin && (
            <Select label="Confidentiality" value={editForm.confidentiality || 'RESTRICTED'} onChange={(e) => setEditForm({ ...editForm, confidentiality: e.target.value })}>
              <option value="GENERAL">General</option><option value="RESTRICTED">Restricted</option><option value="HIGHLY_CONFIDENTIAL">Highly Confidential</option>
            </Select>
          )}
          <Input label="Reference Number" value={editForm.reference_number || ''} onChange={(e) => setEditForm({ ...editForm, reference_number: e.target.value })} />
          <Textarea label="Description" value={editForm.description || ''} onChange={(e) => setEditForm({ ...editForm, description: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setEditDoc(null)}>Cancel</Button>
            <Button type="submit">Save Metadata</Button>
          </div>
        </form>
      </Modal>

      {/* Replace Version Modal */}
      <Modal open={!!replaceDoc} onClose={() => setReplaceDoc(null)} title={`Replace Document — ${replaceDoc?.title || ''}`}>
        <form onSubmit={handleReplace} className="space-y-4 text-xs">
          <p className="text-slate-600">Previous version (v{replaceDoc?.version_number}) will be preserved in version history.</p>
          <Input label="New File *" type="file" required accept=".pdf,.doc,.docx,.xls,.xlsx,.jpg,.jpeg,.png,.webp" onChange={(e) => setReplaceFile(e.target.files?.[0] || null)} />
          <Input label="Reason for Replacement" value={replaceReason} onChange={(e) => setReplaceReason(e.target.value)} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setReplaceDoc(null)}>Cancel</Button>
            <Button type="submit">Upload New Version</Button>
          </div>
        </form>
      </Modal>

      {/* Verify / Reject Modal */}
      <Modal open={!!verifyDoc} onClose={() => setVerifyDoc(null)} title={`Verify Document — ${verifyDoc?.title || ''}`}>
        <form onSubmit={handleVerify} className="space-y-4 text-xs">
          <Select label="Verification Status" value={verifyStatus} onChange={(e) => setVerifyStatus(e.target.value)}>
            <option value="VERIFIED">Verified</option>
            <option value="REJECTED">Rejected (reason required)</option>
            <option value="PENDING_REVIEW">Pending Review</option>
          </Select>
          <Textarea label={verifyStatus === 'REJECTED' ? 'Rejection Reason *' : 'Review Notes'} required={verifyStatus === 'REJECTED'} value={verifyNote} onChange={(e) => setVerifyNote(e.target.value)} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setVerifyDoc(null)}>Cancel</Button>
            <Button type="submit" variant={verifyStatus === 'REJECTED' ? 'danger' : 'primary'}>
              {verifyStatus === 'REJECTED' ? <><XCircle className="w-3.5 h-3.5" /> Reject</> : 'Save Status'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Version History Modal */}
      <Modal open={!!versionsDoc} onClose={() => setVersionsDoc(null)} title={`Version History — ${versionsDoc?.title || ''}`}>
        <div className="divide-y border rounded-xl text-xs">
          {versions.map((v) => (
            <div key={v.id} className="p-3 flex justify-between gap-2">
              <div><b>v{v.version_number}</b> — {v.original_filename}<div className="text-slate-500">{v.reason || '—'} • By {v.uploaded_by_name}</div></div>
              <span className="text-slate-400 shrink-0">{formatDateTimeIST(v.created_at)}</span>
            </div>
          ))}
        </div>
      </Modal>

      {/* New Category Modal */}
      <Modal open={catOpen} onClose={() => setCatOpen(false)} title="Create Document Category">
        <form onSubmit={handleCreateCat} className="space-y-3 text-xs">
          <Input label="Category Code *" required value={catForm.code} onChange={(e) => setCatForm({ ...catForm, code: e.target.value })} />
          <Input label="Category Name *" required value={catForm.name} onChange={(e) => setCatForm({ ...catForm, name: e.target.value })} />
          <Select label="Default Confidentiality" value={catForm.default_confidentiality} onChange={(e) => setCatForm({ ...catForm, default_confidentiality: e.target.value })}>
            <option value="GENERAL">General</option><option value="RESTRICTED">Restricted</option><option value="HIGHLY_CONFIDENTIAL">Highly Confidential</option>
          </Select>
          <Input label="Description" value={catForm.description} onChange={(e) => setCatForm({ ...catForm, description: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setCatOpen(false)}>Cancel</Button>
            <Button type="submit">Create Category</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
