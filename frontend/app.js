const API = '/api';
const $ = (id) => document.getElementById(id);
const FIELDS = ['room_id', 'borrower', 'nim', 'purpose', 'date', 'start_time', 'end_time'];
const STATUSES = ['Booked', 'Checked-In', 'Selesai', 'Dibatalkan'];
let reservations = [];

function say(text, bad) {
  $('msg').textContent = text;
  $('msg').className = bad ? 'err' : 'good';
}

async function api(path, opts = {}) {
  const res = await fetch(API + path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  const handled = res.headers.get('X-Handled-By');
  if (handled) $('handled').textContent = handled;
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body.data;
}

async function loadRooms() {
  const rooms = await api('/rooms');
  $('room_id').innerHTML = rooms
    .map((r) => `<option value="${r.id}">${esc(r.name)} (${esc(r.type)}, ${r.capacity} org)</option>`)
    .join('');
}

async function loadReservations() {
  const d = $('fDate').value;
  reservations = await api('/reservations' + (d ? `?date=${d}` : ''));
  $('rows').innerHTML = reservations.map(row).join('') ||
    '<tr><td colspan="7">Belum ada reservasi.</td></tr>';
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function row(r) {
  const opts = STATUSES.map((s) => `<option ${s === r.status ? 'selected' : ''}>${s}</option>`).join('');
  return `<tr>
    <td>${r.id}</td><td>${esc(r.room_name)}</td>
    <td>${esc(r.borrower)} (${esc(r.nim)})</td><td>${r.date}</td>
    <td>${r.start_time}-${r.end_time}</td>
    <td><select onchange="setStatus(${r.id}, this.value)">${opts}</select></td>
    <td class="act">
      <button class="sm ghost" onclick="startEdit(${r.id})">Edit</button>
      <button class="sm danger" onclick="del(${r.id})">Hapus</button>
    </td></tr>`;
}

async function setStatus(id, status) {
  try {
    await api(`/reservations/${id}`, { method: 'PUT', body: JSON.stringify({ status }) });
    say(`Status #${id} -> ${status}`);
  } catch (e) { say(e.message, true); }
  loadReservations();
}

async function del(id) {
  if (!confirm(`Hapus reservasi #${id}?`)) return;
  try {
    await api(`/reservations/${id}`, { method: 'DELETE' });
    say(`Reservasi #${id} dihapus`);
  } catch (e) { say(e.message, true); }
  loadReservations();
}

function startEdit(id) {
  const r = reservations.find((x) => x.id === id);
  if (!r) return;
  $('editId').value = id;
  FIELDS.forEach((f) => ($(f).value = r[f]));
  $('formTitle').textContent = `Edit Reservasi #${id}`;
  $('cancelEdit').hidden = false;
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function resetForm() {
  $('form').reset();
  $('editId').value = '';
  $('formTitle').textContent = 'Buat Reservasi';
  $('cancelEdit').hidden = true;
}

$('form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const body = {};
  FIELDS.forEach((f) => (body[f] = f === 'room_id' ? Number($(f).value) : $(f).value));
  const id = $('editId').value;
  try {
    await api(id ? `/reservations/${id}` : '/reservations', {
      method: id ? 'PUT' : 'POST',
      body: JSON.stringify(body),
    });
    say(id ? `Reservasi #${id} diperbarui` : 'Reservasi berhasil dibuat');
    resetForm();
    loadReservations();
  } catch (err) { say(err.message, true); }
});

$('cancelEdit').onclick = resetForm;
$('reload').onclick = loadReservations;
$('fDate').onchange = loadReservations;

loadRooms().then(loadReservations).catch((e) => say(e.message, true));
