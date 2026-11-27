if (!getToken()) location.href = 'admin-login.html';
const $ = id => document.getElementById(id);
const TITLES = {home: 'Dashboard', analytics: 'Analytics', issues: 'Student Issues', articles: 'Knowledge Articles', pdfs: 'PDF Management', faqs: 'FAQ Management'};
const loaders = {home: loadHome, analytics: loadAnalytics, issues: loadIssues, articles: loadArticles, pdfs: loadPdfs, faqs: loadFaqs};
const faqModal = new bootstrap.Modal($('faqModal')), viewModal = new bootstrap.Modal($('viewModal'));
let charts = {}, editArticle = null, editFaq = null, faqCache = [], artCache = [];

function show(v) {
  document.querySelectorAll('.view').forEach(s => s.classList.add('d-none'));
  $('v-' + v).classList.remove('d-none');
  document.querySelectorAll('[data-view]').forEach(a => a.classList.toggle('active', a.dataset.view === v));
  $('viewTitle').textContent = TITLES[v];
  $('sidebar').classList.remove('open');
  loaders[v]().catch(e => toast(e.message, 'danger'));
}
document.querySelectorAll('[data-view]').forEach(a => a.onclick = () => show(a.dataset.view));
$('menuBtn').onclick = () => $('sidebar').classList.toggle('open');
$('logout').onclick = () => { localStorage.removeItem('token'); location.href = 'admin-login.html'; };

/* HOME */
async function loadHome() {
  $('who').textContent = (await api('/admin/me')).username;
  const logs = await api('/admin/activity');
  $('activity').innerHTML = logs.length ? logs.map(l => `<div class="d-flex justify-content-between muted"><span>${esc(l.action)}</span><span>${fmtDate(l.timestamp)}</span></div>`).join('') : '<span class="muted">No activity yet.</span>';
}
$('pwForm').addEventListener('submit', async e => {
  e.preventDefault();
  try { await api('/admin/change-password', {method: 'POST', body: {old_password: $('oldPw').value, new_password: $('newPw').value}}); toast('Password updated', 'success'); e.target.reset(); }
  catch (err) { toast(err.message, 'danger'); }
});

/* ANALYTICS */
async function loadAnalytics() {
  const s = await api('/admin/analytics');
  const cards = [['Total Articles', s.total_articles], ['Total Tickets', s.total_tickets], ['Total PDFs', s.total_pdfs], ['Total Queries', s.total_queries]];
  $('stats').innerHTML = cards.map(([l, n]) => `<div class="col-6 col-lg-3"><div class="glass hover stat"><div class="n">${n}</div><div class="muted">${l}</div></div></div>`).join('');
  $('top').innerHTML = s.top_questions.map(t => `<div class="d-flex justify-content-between"><span>${esc(t.question)}</span><span class="tag">${t.count}×</span></div>`).join('') || '<span class="muted">No queries yet.</span>';
  $('recent').innerHTML = s.recent_queries.map(r => `<div class="d-flex justify-content-between muted"><span>${esc(r.question)}</span><span>${fmtDate(r.timestamp)}</span></div>`).join('') || '<span class="muted">No queries yet.</span>';
  Object.values(charts).forEach(c => c.destroy());
  Chart.defaults.color = '#cfdcff';
  charts.line = new Chart($('lineChart'), {type: 'line', data: {labels: s.queries_per_day.labels, datasets: [{label: 'Queries', data: s.queries_per_day.values, borderColor: '#2f6bff', backgroundColor: 'rgba(47,107,255,.25)', fill: true, tension: .35}]}, options: {scales: {y: {beginAtZero: true, ticks: {precision: 0}}}}});
  charts.pie = new Chart($('pieChart'), {type: 'doughnut', data: {labels: Object.keys(s.tickets_by_status), datasets: [{data: Object.values(s.tickets_by_status), backgroundColor: ['#a67b0b', '#2f6bff', '#1b8a4b', '#e5484d'], borderWidth: 0}]}});
}
$('reportBtn').onclick = async () => {
  const res = await fetch('/api/admin/report.csv', {headers: {Authorization: 'Bearer ' + getToken()}});
  if (!res.ok) return toast('Could not download report', 'danger');
  const a = document.createElement('a'); a.href = URL.createObjectURL(await res.blob()); a.download = 'helpdesk_report.csv'; a.click();
};

/* ISSUES */
async function loadIssues() {
  const list = await api('/admin/tickets?status=' + encodeURIComponent($('statusFilter').value));
  $('tickets').innerHTML = list.map(t => `
    <div class="col-md-6 col-xl-4"><div class="glass hover h-100 d-flex flex-column fade-up">
      <div class="d-flex justify-content-between"><h5>${esc(t.student_name)}</h5><span class="status ${t.status}">${t.status}</span></div>
      <div class="muted">${esc(t.register_no)} · ${esc(t.department)} · ${esc(t.category)}</div>
      <p class="mt-3">${esc(t.issue.slice(0, 120))}${t.issue.length > 120 ? '…' : ''}</p>
      <div class="mt-auto d-flex flex-wrap gap-2 align-items-center">
        <button class="btn btn-outline-light btn-sm" data-view-t="${t.id}">View</button>
        <select class="form-select form-select-sm w-auto" data-status="${t.id}">${['Pending', 'In Progress', 'Resolved', 'Rejected'].map(s => `<option ${s === t.status ? 'selected' : ''}>${s}</option>`).join('')}</select>
        <button class="btn btn-danger btn-sm" data-del="${t.id}">Delete</button></div></div></div>`).join('') || '<p class="muted">No tickets found.</p>';
  $('tickets').querySelectorAll('[data-view-t]').forEach(b => b.onclick = () => {
    const t = list.find(x => x.id == b.dataset.viewT);
    $('vTitle').textContent = `Ticket #${t.id} — ${t.student_name}`;
    $('vBody').textContent = `Register No: ${t.register_no}\nDepartment: ${t.department}\nCategory: ${t.category}\nStatus: ${t.status}\nSubmitted: ${fmtDate(t.created_at)}\n\n${t.issue}`; viewModal.show();
  });
  $('tickets').querySelectorAll('[data-status]').forEach(s => s.onchange = async () => {
    try { await api(`/admin/tickets/${s.dataset.status}/status`, {method: 'PUT', body: {status: s.value}}); toast('Status updated', 'success'); loadIssues(); } catch (e) { toast(e.message, 'danger'); }
  });
  $('tickets').querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
    if (!confirm('Delete this ticket?')) return;
    try { await api('/admin/tickets/' + b.dataset.del, {method: 'DELETE'}); loadIssues(); } catch (e) { toast(e.message, 'danger'); }
  });
}
$('statusFilter').onchange = loadIssues;

/* ARTICLES */
function resetArtForm() { editArticle = null; $('artForm').reset(); $('artFormTitle').textContent = 'Add Article'; $('artSubmit').textContent = 'Publish Article'; $('artCancel').classList.add('d-none'); }
$('artCancel').onclick = resetArtForm;
$('artForm').addEventListener('submit', async e => {
  e.preventDefault();
  const body = {title: $('aTitle').value.trim(), tag: $('aTag').value.trim(), content: $('aContent').value.trim()};
  try {
    await api(editArticle ? '/admin/articles/' + editArticle : '/admin/articles', {method: editArticle ? 'PUT' : 'POST', body});
    toast(editArticle ? 'Article updated' : 'Article published', 'success'); resetArtForm(); loadArticles();
  } catch (err) { toast(err.message, 'danger'); }
});
async function loadArticles() {
  const tags = await api('/articles/tags'), cur = $('artTag').value;
  $('artTag').innerHTML = '<option value="">All tags</option>' + tags.map(t => `<option ${t === cur ? 'selected' : ''}>${esc(t)}</option>`).join('');
  artCache = await api(`/articles?q=${encodeURIComponent($('artSearch').value.trim())}&tag=${encodeURIComponent($('artTag').value)}`);
  $('artList').innerHTML = artCache.map(a => `
    <div class="glass hover fade-up"><div class="d-flex justify-content-between align-items-start gap-2">
      <div><span class="tag">${esc(a.tag)}</span><h5 class="mt-2">${esc(a.title)}</h5><div class="muted">${fmtDate(a.created_at)}</div></div>
      <div class="d-flex gap-2"><button class="btn btn-outline-light btn-sm" data-edit="${a.id}">Edit</button><button class="btn btn-danger btn-sm" data-del="${a.id}">Delete</button></div></div>
      <p class="muted mt-2 mb-0">${esc(a.content.slice(0, 140))}${a.content.length > 140 ? '…' : ''}</p></div>`).join('') || '<p class="muted">No articles found.</p>';
  $('artList').querySelectorAll('[data-edit]').forEach(b => b.onclick = () => {
    const a = artCache.find(x => x.id == b.dataset.edit); editArticle = a.id;
    $('aTitle').value = a.title; $('aTag').value = a.tag; $('aContent').value = a.content;
    $('artFormTitle').textContent = 'Edit Article'; $('artSubmit').textContent = 'Update Article'; $('artCancel').classList.remove('d-none'); window.scrollTo({top: 0, behavior: 'smooth'});
  });
  $('artList').querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
    if (!confirm('Delete this article?')) return;
    try { await api('/admin/articles/' + b.dataset.del, {method: 'DELETE'}); loadArticles(); } catch (e) { toast(e.message, 'danger'); }
  });
}
$('artSearch').oninput = () => { clearTimeout(window._t); window._t = setTimeout(loadArticles, 250); };
$('artTag').onchange = loadArticles;

/* PDFS */
async function loadPdfs() {
  const list = await api('/pdfs');
  $('pdfList').innerHTML = list.map(p => `
    <div class="col-md-6 col-xl-4"><div class="glass hover fade-up"><div style="font-size:1.8rem">📕</div><strong>${esc(p.filename)}</strong>
      <div class="muted">${fmtDate(p.upload_date)} · ${p.chunks} chunks indexed</div>
      <div class="d-flex gap-2 mt-3"><a class="btn btn-primary btn-sm" href="/api/pdfs/${p.id}/download">Download</a><button class="btn btn-danger btn-sm" data-del="${p.id}">Delete</button></div></div></div>`).join('') || '<p class="muted">No documents uploaded yet.</p>';
  $('pdfList').querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
    if (!confirm('Delete this document and remove it from the AI knowledge base?')) return;
    try { await api('/admin/pdfs/' + b.dataset.del, {method: 'DELETE'}); loadPdfs(); } catch (e) { toast(e.message, 'danger'); }
  });
}
$('uploadBtn').onclick = async () => {
  const f = $('file').files[0]; if (!f) return toast('Choose a file first', 'warning');
  const fd = new FormData(); fd.append('file', f);
  $('uploadBtn').disabled = true; $('uploadBtn').textContent = 'Processing… (first upload downloads the embedding model)';
  try { await api('/admin/pdfs', {method: 'POST', body: fd}); toast('Uploaded and indexed', 'success'); $('file').value = ''; loadPdfs(); }
  catch (e) { toast(e.message, 'danger'); }
  $('uploadBtn').disabled = false; $('uploadBtn').textContent = 'Upload PDF';
};

/* FAQS */
async function loadFaqs() {
  faqCache = await api('/faqs?q=' + encodeURIComponent($('faqSearch').value.trim()));
  $('faqList').innerHTML = faqCache.map(f => `
    <div class="col-md-6"><div class="glass hover h-100 fade-up"><h5>❓ ${esc(f.question)}</h5><p class="muted">${esc(f.answer)}</p>
      <div class="d-flex gap-2"><button class="btn btn-outline-light btn-sm" data-edit="${f.id}">Edit</button><button class="btn btn-danger btn-sm" data-del="${f.id}">Delete</button></div></div></div>`).join('') || '<p class="muted">No FAQs found.</p>';
  $('faqList').querySelectorAll('[data-edit]').forEach(b => b.onclick = () => {
    const f = faqCache.find(x => x.id == b.dataset.edit); editFaq = f.id; $('fQ').value = f.question; $('fA').value = f.answer; $('faqModalTitle').textContent = 'Edit FAQ'; faqModal.show();
  });
  $('faqList').querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
    if (!confirm('Delete this FAQ?')) return;
    try { await api('/admin/faqs/' + b.dataset.del, {method: 'DELETE'}); loadFaqs(); } catch (e) { toast(e.message, 'danger'); }
  });
}
$('addFaq').onclick = () => { editFaq = null; $('faqForm').reset(); $('faqModalTitle').textContent = 'Add FAQ'; faqModal.show(); };
$('faqForm').addEventListener('submit', async e => {
  e.preventDefault();
  try { await api(editFaq ? '/admin/faqs/' + editFaq : '/admin/faqs', {method: editFaq ? 'PUT' : 'POST', body: {question: $('fQ').value.trim(), answer: $('fA').value.trim()}}); faqModal.hide(); loadFaqs(); }
  catch (err) { toast(err.message, 'danger'); }
});
$('faqSearch').oninput = () => { clearTimeout(window._t2); window._t2 = setTimeout(loadFaqs, 250); };

show('home');
