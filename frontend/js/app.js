/* ═══════════════════════════════════════════════════════════
   CloudVault  –  Dashboard App  (app.js)
   Full enterprise logic: auth, files, folders, upload,
   share, preview, search, sort, context menu, toast, settings
════════════════════════════════════════════════════════════ */

const API = "http://localhost:5000/api";

// ── State ─────────────────────────────────────────────────
let state = {
  token: localStorage.getItem("cv_token"),
  user: JSON.parse(localStorage.getItem("cv_user") || "null"),
  view: "myfiles",         // myfiles | shared | recent | starred | trash
  currentFolder: null,     // folder _id or null (root)
  folderStack: [],         // [{id, name}] breadcrumb trail
  files: [],
  folders: [],
  sortField: "createdAt",
  sortOrder: "desc",
  viewMode: "grid",        // grid | list
  ctxTarget: null,         // {type: 'file'|'folder', data: {...}}
  shareTarget: null,       // file being shared
  renameTarget: null,      // {type, data}
  previewFile: null,
  selectedFolderColor: "#5F6DF0",
};

// ── Guard: redirect if not logged in ─────────────────────
if (!state.token) window.location.href = "index.html";

// ═══════════════════════════════════════════════════════════
// INIT
// ═══════════════════════════════════════════════════════════
window.addEventListener("DOMContentLoaded", async () => {
  await refreshUser();
  renderUserUI();
  setupDragDrop();
  await loadAll();
});

// ═══════════════════════════════════════════════════════════
// API HELPERS
// ═══════════════════════════════════════════════════════════
async function apiFetch(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
  if (options.body instanceof FormData) delete headers["Content-Type"];

  const res = await fetch(`${API}${path}`, { ...options, headers });

  if (res.status === 401) { logout(); return null; }

  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.message || "Request failed");
  return data;
}

// ═══════════════════════════════════════════════════════════
// USER
// ═══════════════════════════════════════════════════════════
async function refreshUser() {
  try {
    const data = await apiFetch("/auth/me");
    if (!data) return;
    state.user = data.user;
    localStorage.setItem("cv_user", JSON.stringify(data.user));
    updateStorageMeter(data.user);
  } catch (_) {}
}

function renderUserUI() {
  const u = state.user;
  if (!u) return;

  const initial = (u.name || u.email || "?")[0].toUpperCase();

  // Top avatar
  const topAvatar = document.getElementById("topAvatar");
  topAvatar.innerHTML = u.avatar ? `<img src="${u.avatar}" alt=""/>` : initial;

  document.getElementById("topName").textContent = u.name || "User";
  document.getElementById("pdName").textContent = u.name;
  document.getElementById("pdEmail").textContent = u.email;

  const pdAvatar = document.getElementById("pdAvatar");
  pdAvatar.innerHTML = u.avatar ? `<img src="${u.avatar}" alt=""/>` : initial;

  // Settings pre-fill
  document.getElementById("settingName").value = u.name || "";
}

function updateStorageMeter(user) {
  const used = user.storageUsed || 0;
  const limit = user.storageLimit || 5 * 1024 * 1024 * 1024;
  const pct = Math.min(100, Math.round((used / limit) * 100));

  document.getElementById("storageFill").style.width = pct + "%";
  document.getElementById("storagePct").textContent = `${pct}% used`;
  document.getElementById("storageText").textContent =
    `${fmtSize(used)} / ${fmtSize(limit)}`;
}

// ═══════════════════════════════════════════════════════════
// NAVIGATION / VIEWS
// ═══════════════════════════════════════════════════════════
async function switchView(view) {
  state.view = view;
  state.currentFolder = null;
  state.folderStack = [];

  document.querySelectorAll(".nav-item").forEach((el) =>
    el.classList.toggle("active", el.dataset.view === view)
  );

  const titles = {
    myfiles: "My Files", shared: "Shared with Me",
    recent: "Recent", starred: "Starred", trash: "Trash",
  };
  document.getElementById("sectionTitle").textContent = titles[view] || "Files";
  renderBreadcrumb();

  await loadAll();
}

function navigateToFolder(folderId, folderName) {
  state.folderStack.push({ id: folderId, name: folderName });
  state.currentFolder = folderId;
  renderBreadcrumb();
  loadAll();
}

async function navigateToRoot() {
  state.currentFolder = null;
  state.folderStack = [];
  renderBreadcrumb();
  await loadAll();
}

async function navigateToBreadcrumb(index) {
  state.folderStack = state.folderStack.slice(0, index + 1);
  state.currentFolder = state.folderStack[index]?.id || null;
  renderBreadcrumb();
  await loadAll();
}

function renderBreadcrumb() {
  const el = document.getElementById("breadcrumb");
  const rootLabel = { myfiles: "My Files", shared: "Shared", recent: "Recent", starred: "Starred", trash: "Trash" }[state.view];

  let html = `<span class="crumb ${state.folderStack.length === 0 ? "active" : ""}" onclick="navigateToRoot()">${rootLabel}</span>`;

  state.folderStack.forEach((f, i) => {
    html += `<span class="crumb-sep">›</span>`;
    html += `<span class="crumb ${i === state.folderStack.length - 1 ? "active" : ""}" onclick="navigateToBreadcrumb(${i})">${escHtml(f.name)}</span>`;
  });

  el.innerHTML = html;
}

// ═══════════════════════════════════════════════════════════
// LOAD FILES & FOLDERS
// ═══════════════════════════════════════════════════════════
async function loadAll() {
  showLoading();
  try {
    if (state.view === "myfiles") {
      const [fRes, fileRes] = await Promise.all([
        apiFetch(`/folders?parent=${state.currentFolder || ""}`),
        apiFetch(`/files?folder=${state.currentFolder || ""}&sort=${state.sortField}&order=${state.sortOrder}`),
      ]);
      state.folders = fRes?.folders || [];
      state.files = fileRes?.files || [];
    } else if (state.view === "shared") {
      const r = await apiFetch("/files/shared-with-me");
      state.files = r?.files || [];
      state.folders = [];
    } else if (state.view === "recent") {
      const r = await apiFetch("/files/recent");
      state.files = r?.files || [];
      state.folders = [];
    } else if (state.view === "starred") {
      const r = await apiFetch(`/files?starred=true&sort=${state.sortField}&order=${state.sortOrder}`);
      state.files = r?.files || [];
      state.folders = [];
    } else if (state.view === "trash") {
      const r = await apiFetch("/files?trashed=true");
      state.files = r?.files || [];
      state.folders = [];
    }

    renderContent();
    await refreshUser();
  } catch (err) {
    toast(err.message, "error");
  }
}

// ═══════════════════════════════════════════════════════════
// RENDER
// ═══════════════════════════════════════════════════════════
function renderContent() {
  const total = state.files.length + state.folders.length;
  document.getElementById("itemCount").textContent = total > 0 ? `${total} items` : "";

  renderFolders();
  renderFiles();

  const empty = total === 0;
  document.getElementById("emptyState").style.display = empty ? "block" : "none";

  const emptyIcons = { myfiles: "📂", shared: "👥", recent: "🕐", starred: "⭐", trash: "🗑" };
  const emptyTitles = { myfiles: "No files here", shared: "Nothing shared with you", recent: "No recent files", starred: "No starred files", trash: "Trash is empty" };
  const emptySubs = { myfiles: "Upload files or create a folder to get started", shared: "Files shared with you will appear here", recent: "Open files to see them here", starred: "Star files to find them quickly", trash: "Deleted files appear here" };

  document.getElementById("emptyIcon").textContent = emptyIcons[state.view] || "📂";
  document.getElementById("emptyTitle").textContent = emptyTitles[state.view] || "No files";
  document.getElementById("emptySub").textContent = emptySubs[state.view] || "";
}

function renderFolders() {
  const container = document.getElementById("foldersContainer");
  if (!state.folders.length) { container.innerHTML = ""; return; }

  const grid = document.createElement("div");
  grid.className = "folders-grid";

  state.folders.forEach((f) => {
    const card = document.createElement("div");
    card.className = "folder-card";
    card.ondblclick = () => navigateToFolder(f._id, f.name);
    card.oncontextmenu = (e) => openCtxMenu(e, "folder", f);

    card.innerHTML = `
      <div class="card-actions">
        <button title="Rename" onclick="event.stopPropagation(); openRename('folder','${f._id}','${escAttr(f.name)}')">✏</button>
        <button title="Delete" onclick="event.stopPropagation(); deleteFolder('${f._id}')">🗑</button>
      </div>
      <div class="folder-icon" style="color:${f.color || '#5F6DF0'}">📁</div>
      <div class="folder-name">${escHtml(f.name)}</div>
      <div class="folder-meta">${timeAgo(f.createdAt)}</div>
    `;
    grid.appendChild(card);
  });

  container.innerHTML = "";
  container.appendChild(grid);
}

function renderFiles() {
  const container = document.getElementById("filesContainer");
  if (!state.files.length) { container.innerHTML = ""; return; }

  if (state.viewMode === "grid") {
    renderFilesGrid(container);
  } else {
    renderFilesList(container);
  }
}

function renderFilesGrid(container) {
  const grid = document.createElement("div");
  grid.className = "files-grid";

  state.files.forEach((f) => {
    const card = buildFileCard(f);
    grid.appendChild(card);
  });

  container.innerHTML = "";
  container.appendChild(grid);
}

function buildFileCard(f) {
  const card = document.createElement("div");
  card.className = "file-card";
  card.ondblclick = () => openPreview(f);
  card.oncontextmenu = (e) => openCtxMenu(e, "file", f);

  const icon = getFileIcon(f.mimeType, f.extension);
  const isImage = f.mimeType?.startsWith("image/");
  const ext = (f.extension || "").toUpperCase().slice(0, 5);

  card.innerHTML = `
    <div class="card-actions">
      <button title="Star" onclick="event.stopPropagation(); toggleStar('${f._id}')">${f.isStarred ? "⭐" : "☆"}</button>
      <button title="Share" onclick="event.stopPropagation(); openShareModal('${f._id}')">🔗</button>
      <button title="Delete" onclick="event.stopPropagation(); deleteFile('${f._id}')">🗑</button>
    </div>
    <div class="file-thumb">
      ${isImage ? `<img src="${f.fileUrl}" alt="" loading="lazy" onerror="this.style.display='none'; this.nextElementSibling.style.display='block'"/>
        <span style="display:none;font-size:44px">${icon}</span>` : `<span style="font-size:44px">${icon}</span>`}
      ${ext ? `<span class="file-type-badge">${ext}</span>` : ""}
    </div>
    <div class="file-info">
      <div class="file-name" title="${escAttr(f.displayName || f.originalName)}">${escHtml(f.displayName || f.originalName)}</div>
      <div class="file-meta">${fmtSize(f.fileSize)} · ${timeAgo(f.createdAt)}</div>
    </div>
  `;
  return card;
}

function renderFilesList(container) {
  const list = document.createElement("div");
  list.className = "files-list";

  const header = document.createElement("div");
  header.className = "files-list-header";
  header.innerHTML = `<span></span><span>Name</span><span>Owner</span><span>Size</span><span>Modified</span>`;
  list.appendChild(header);

  state.files.forEach((f) => {
    const row = document.createElement("div");
    row.className = "file-row";
    row.ondblclick = () => openPreview(f);
    row.oncontextmenu = (e) => openCtxMenu(e, "file", f);

    row.innerHTML = `
      <span class="file-icon">${getFileIcon(f.mimeType, f.extension)}</span>
      <span class="file-name-col">
        ${f.isStarred ? '<span class="star-badge">⭐</span> ' : ""}
        ${escHtml(f.displayName || f.originalName)}
      </span>
      <span class="file-size-col">${fmtSize(f.fileSize)}</span>
      <span class="file-date-col">${timeAgo(f.createdAt)}</span>
      <div class="file-actions-col">
        <button class="icon-btn" title="Preview" onclick="event.stopPropagation(); openPreview(state.files.find(x=>x._id==='${f._id}'))">👁</button>
        <button class="icon-btn" title="Download" onclick="event.stopPropagation(); downloadFile('${f._id}')">⬇</button>
        <button class="icon-btn" title="Share" onclick="event.stopPropagation(); openShareModal('${f._id}')">🔗</button>
        <button class="icon-btn" title="Delete" onclick="event.stopPropagation(); deleteFile('${f._id}')">🗑</button>
      </div>
    `;
    list.appendChild(row);
  });

  container.innerHTML = "";
  container.appendChild(list);
}

function showLoading() {
  document.getElementById("filesContainer").innerHTML = `<div style="color:var(--muted);font-size:14px;padding:40px 0;text-align:center">Loading…</div>`;
  document.getElementById("foldersContainer").innerHTML = "";
}

// ═══════════════════════════════════════════════════════════
// UPLOAD
// ═══════════════════════════════════════════════════════════
function triggerUpload() { document.getElementById("fileInput").click(); }

function handleFileSelect(files) {
  if (!files || !files.length) return;
  uploadFiles(Array.from(files));
}

async function uploadFiles(files) {
  const panel = document.getElementById("uploadPanel");
  const upItems = document.getElementById("upItems");
  panel.style.display = "block";
  upItems.innerHTML = "";

  document.getElementById("upTitle").textContent = `Uploading ${files.length} file${files.length > 1 ? "s" : ""}…`;

  let successCount = 0;

  for (const file of files) {
    // Build UI row
    const item = document.createElement("div");
    item.className = "up-item";
    item.innerHTML = `
      <div class="up-item-name">${escHtml(file.name)}</div>
      <div class="up-item-bar"><div class="up-item-fill" style="width:0%" id="fill_${file.name.replace(/\W/g, "_")}"></div></div>
      <div class="up-item-status" id="status_${file.name.replace(/\W/g, "_")}">Uploading…</div>
    `;
    upItems.appendChild(item);

    const fillId = "fill_" + file.name.replace(/\W/g, "_");
    const statusId = "status_" + file.name.replace(/\W/g, "_");

    try {
      const fd = new FormData();
      fd.append("files", file);
      if (state.currentFolder) fd.append("folder", state.currentFolder);

      // XHR for progress
      await new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("POST", `${API}/files/upload`);
        xhr.setRequestHeader("Authorization", `Bearer ${state.token}`);

        xhr.upload.onprogress = (e) => {
          if (e.lengthComputable) {
            const pct = Math.round((e.loaded / e.total) * 100);
            const fill = document.getElementById(fillId);
            if (fill) fill.style.width = pct + "%";
          }
        };

        xhr.onload = () => {
          if (xhr.status >= 200 && xhr.status < 300) {
            const status = document.getElementById(statusId);
            if (status) { status.textContent = "Done ✓"; status.className = "up-item-status done"; }
            successCount++;
            resolve();
          } else {
            reject(new Error(JSON.parse(xhr.responseText)?.message || "Upload failed"));
          }
        };

        xhr.onerror = () => reject(new Error("Network error"));
        xhr.send(fd);
      });

    } catch (err) {
      const status = document.getElementById(statusId);
      if (status) { status.textContent = `Failed: ${err.message}`; status.className = "up-item-status error"; }
    }
  }

  document.getElementById("upTitle").textContent =
    `${successCount} of ${files.length} uploaded`;

  await loadAll();
  setTimeout(closeUploadPanel, 3000);
}

function closeUploadPanel() {
  document.getElementById("uploadPanel").style.display = "none";
}

// ═══════════════════════════════════════════════════════════
// DRAG & DROP
// ═══════════════════════════════════════════════════════════
function setupDragDrop() {
  const main = document.querySelector(".main");
  const dz = document.getElementById("dropzone");

  let dragCount = 0;

  main.addEventListener("dragenter", (e) => {
    e.preventDefault();
    dragCount++;
    dz.classList.add("active", "dragging-over");
  });

  main.addEventListener("dragleave", (e) => {
    dragCount--;
    if (dragCount <= 0) { dragCount = 0; dz.classList.remove("dragging-over"); if (!dz.classList.contains("pinned")) dz.classList.remove("active"); }
  });

  main.addEventListener("dragover", (e) => e.preventDefault());

  main.addEventListener("drop", async (e) => {
    e.preventDefault();
    dragCount = 0;
    dz.classList.remove("active", "dragging-over");
    const files = Array.from(e.dataTransfer.files);
    if (files.length) uploadFiles(files);
  });
}

// ═══════════════════════════════════════════════════════════
// SEARCH
// ═══════════════════════════════════════════════════════════
let searchTimer;
function handleSearch(val) {
  document.getElementById("searchClear").style.display = val ? "block" : "none";
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => doSearch(val), 350);
}

async function doSearch(q) {
  if (!q) { await loadAll(); return; }
  try {
    const r = await apiFetch(`/files?search=${encodeURIComponent(q)}&sort=${state.sortField}&order=${state.sortOrder}`);
    state.files = r?.files || [];
    state.folders = [];
    document.getElementById("sectionTitle").textContent = `Results for "${q}"`;
    renderContent();
  } catch (err) { toast(err.message, "error"); }
}

function clearSearch() {
  const input = document.getElementById("searchInput");
  input.value = "";
  document.getElementById("searchClear").style.display = "none";
  document.getElementById("sectionTitle").textContent = "My Files";
  loadAll();
}

// ═══════════════════════════════════════════════════════════
// SORT & VIEW
// ═══════════════════════════════════════════════════════════
function openSortMenu() {
  const m = document.getElementById("sortMenu");
  m.style.display = m.style.display === "none" ? "block" : "none";
}

function setSort(field, order) {
  state.sortField = field;
  state.sortOrder = order;
  document.getElementById("sortMenu").style.display = "none";
  loadAll();
}

function toggleView() {
  state.viewMode = state.viewMode === "grid" ? "list" : "grid";
  document.getElementById("viewIcon").innerHTML = state.viewMode === "grid"
    ? `<path d="M3 5v14h18V5H3zm4 12H5v-2h2v2zm0-4H5v-2h2v2zm0-4H5V7h2v2zm12 8H9v-2h10v2zm0-4H9v-2h10v2zm0-4H9V7h10v2z"/>`
    : `<path d="M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z"/>`;
  renderFiles();
}

// ═══════════════════════════════════════════════════════════
// FOLDER CRUD
// ═══════════════════════════════════════════════════════════
function openNewFolderModal() {
  document.getElementById("folderNameInput").value = "";
  state.selectedFolderColor = "#5F6DF0";
  document.querySelectorAll(".color-dot").forEach((d) => d.classList.remove("selected"));
  document.querySelector(".color-dot[data-color='#5F6DF0']")?.classList.add("selected");
  openModal("newFolderModal");
}

function selectFolderColor(btn) {
  document.querySelectorAll(".color-dot").forEach((d) => d.classList.remove("selected"));
  btn.classList.add("selected");
  state.selectedFolderColor = btn.dataset.color;
}

async function createFolder() {
  const name = document.getElementById("folderNameInput").value.trim();
  if (!name) { toast("Enter a folder name", "error"); return; }
  try {
    await apiFetch("/folders", {
      method: "POST",
      body: JSON.stringify({ name, parent: state.currentFolder, color: state.selectedFolderColor }),
    });
    closeModal("newFolderModal");
    toast("Folder created", "success");
    await loadAll();
  } catch (err) { toast(err.message, "error"); }
}

async function deleteFolder(id) {
  if (!confirm("Move this folder to trash?")) return;
  try {
    await apiFetch(`/folders/${id}`, { method: "DELETE" });
    toast("Folder moved to trash", "info");
    await loadAll();
  } catch (err) { toast(err.message, "error"); }
}

// ═══════════════════════════════════════════════════════════
// FILE ACTIONS
// ═══════════════════════════════════════════════════════════
async function deleteFile(id) {
  const msg = state.view === "trash" ? "Permanently delete this file?" : "Move this file to trash?";
  if (!confirm(msg)) return;
  try {
    await apiFetch(`/files/${id}`, { method: "DELETE" });
    toast(state.view === "trash" ? "File permanently deleted" : "Moved to trash", "info");
    await loadAll();
  } catch (err) { toast(err.message, "error"); }
}

async function restoreFile(id) {
  try {
    await apiFetch(`/files/${id}/restore`, { method: "POST" });
    toast("File restored", "success");
    await loadAll();
  } catch (err) { toast(err.message, "error"); }
}

async function toggleStar(id) {
  try {
    const r = await apiFetch(`/files/${id}/star`, { method: "PATCH" });
    toast(r.isStarred ? "Starred ⭐" : "Unstarred", "info");
    await loadAll();
  } catch (err) { toast(err.message, "error"); }
}

async function downloadFile(id) {
  try {
    const r = await apiFetch(`/files/${id}/download`);
    window.open(r.url, "_blank");
  } catch (err) { toast(err.message, "error"); }
}

// ═══════════════════════════════════════════════════════════
// RENAME
// ═══════════════════════════════════════════════════════════
function openRename(type, id, currentName) {
  state.renameTarget = { type, id };
  document.getElementById("renameInput").value = currentName;
  openModal("renameModal");
  setTimeout(() => document.getElementById("renameInput").select(), 100);
}

async function submitRename() {
  const name = document.getElementById("renameInput").value.trim();
  if (!name) { toast("Name cannot be empty", "error"); return; }
  const { type, id } = state.renameTarget;
  try {
    if (type === "file") {
      await apiFetch(`/files/${id}/rename`, { method: "PATCH", body: JSON.stringify({ name }) });
    } else {
      await apiFetch(`/folders/${id}`, { method: "PATCH", body: JSON.stringify({ name }) });
    }
    closeModal("renameModal");
    toast("Renamed successfully", "success");
    await loadAll();
  } catch (err) { toast(err.message, "error"); }
}

// ═══════════════════════════════════════════════════════════
// SHARE MODAL
// ═══════════════════════════════════════════════════════════
async function openShareModal(fileId) {
  state.shareTarget = state.files.find((f) => f._id === fileId);
  if (!state.shareTarget) return;

  document.getElementById("shareEmailInput").value = "";
  document.getElementById("generatedLinkWrap").style.display = "none";

  // Render existing shared users
  renderSharedUsers(state.shareTarget.sharedWith || []);

  // Show existing link if present
  if (state.shareTarget.shareToken) {
    const link = `${API}/files/public/${state.shareTarget.shareToken}`;
    document.getElementById("generatedLink").value = link;
    document.getElementById("generatedLinkWrap").style.display = "block";
  }

  openModal("shareModal");
}

function renderSharedUsers(list) {
  const container = document.getElementById("sharedUsersList");
  if (!list.length) { container.innerHTML = ""; return; }
  container.innerHTML = list.map((s) =>
    `<div class="shared-user-row">
      <span>👤 ${escHtml(s.user?.email || s.user || "User")}</span>
      <button class="btn-danger xs" onclick="revokeUserAccess('${s.user?._id || s.user}')">Remove</button>
    </div>`
  ).join("");
}

async function shareWithUser() {
  const email = document.getElementById("shareEmailInput").value.trim();
  if (!email) { toast("Enter an email address", "error"); return; }
  try {
    await apiFetch(`/files/${state.shareTarget._id}/share-user`, {
      method: "POST",
      body: JSON.stringify({ email }),
    });
    toast(`Shared with ${email}`, "success");
    document.getElementById("shareEmailInput").value = "";
    await loadAll();
    openShareModal(state.shareTarget._id);
  } catch (err) { toast(err.message, "error"); }
}

async function revokeUserAccess(uid) {
  try {
    await apiFetch(`/files/${state.shareTarget._id}/share-user/${uid}`, { method: "DELETE" });
    toast("Access revoked", "info");
    await loadAll();
    openShareModal(state.shareTarget._id);
  } catch (err) { toast(err.message, "error"); }
}

async function generateLink() {
  const expiry = document.getElementById("shareLinkExpiry").value;
  try {
    const r = await apiFetch(`/files/${state.shareTarget._id}/share-link`, {
      method: "POST",
      body: JSON.stringify({ expiryHours: expiry ? parseInt(expiry) : undefined }),
    });
    document.getElementById("generatedLink").value = r.link;
    document.getElementById("generatedLinkWrap").style.display = "block";
    toast("Link generated!", "success");
  } catch (err) { toast(err.message, "error"); }
}

function copyLink() {
  const val = document.getElementById("generatedLink").value;
  navigator.clipboard.writeText(val).then(() => toast("Link copied!", "success"));
}

async function revokeLink() {
  try {
    await apiFetch(`/files/${state.shareTarget._id}/share-link`, { method: "DELETE" });
    document.getElementById("generatedLinkWrap").style.display = "none";
    toast("Link revoked", "info");
  } catch (err) { toast(err.message, "error"); }
}

// ═══════════════════════════════════════════════════════════
// PREVIEW
// ═══════════════════════════════════════════════════════════
async function openPreview(file) {
  if (!file) return;
  state.previewFile = file;
  document.getElementById("previewName").textContent = file.displayName || file.originalName;

  const body = document.getElementById("previewBody");
  body.innerHTML = `<div style="color:var(--muted)">Loading preview…</div>`;
  openModal("previewModal");

  try {
    const r = await apiFetch(`/files/${file._id}/preview`);
    const url = r.url;
    const mime = file.mimeType || "";

    if (mime.startsWith("image/")) {
      body.innerHTML = `<img src="${url}" alt="Preview"/>`;
    } else if (mime.startsWith("video/")) {
      body.innerHTML = `<video controls src="${url}" style="max-width:100%;max-height:70vh"></video>`;
    } else if (mime.startsWith("audio/")) {
      body.innerHTML = `<audio controls src="${url}"></audio>`;
    } else if (mime === "application/pdf") {
      body.innerHTML = `<iframe src="${url}"></iframe>`;
    } else if (mime.startsWith("text/") || ["application/json","application/xml"].includes(mime)) {
      const resp = await fetch(url);
      const text = await resp.text();
      body.innerHTML = `<pre style="white-space:pre-wrap;font-size:13px;color:var(--text);max-width:100%;overflow:auto;max-height:65vh;background:rgba(0,0,0,0.3);padding:16px;border-radius:8px">${escHtml(text)}</pre>`;
    } else {
      body.innerHTML = `<div class="preview-no-support"><div class="big-icon">${getFileIcon(mime, file.extension)}</div><p>Preview not available for this file type.</p><button class="btn-primary" onclick="downloadFile('${file._id}')">⬇ Download</button></div>`;
    }
  } catch (err) {
    body.innerHTML = `<div class="preview-no-support"><p>Could not load preview: ${err.message}</p></div>`;
  }
}

function downloadCurrentFile() {
  if (state.previewFile) downloadFile(state.previewFile._id);
}

// ═══════════════════════════════════════════════════════════
// CONTEXT MENU
// ═══════════════════════════════════════════════════════════
function openCtxMenu(e, type, data) {
  e.preventDefault();
  state.ctxTarget = { type, data };

  const menu = document.getElementById("ctxMenu");

  // Show/hide options based on context
  document.getElementById("ctxPreview").style.display   = type === "file" ? "block" : "none";
  document.getElementById("ctxDownload").style.display  = type === "file" ? "block" : "none";
  document.getElementById("ctxShare").style.display     = type === "file" ? "block" : "none";
  document.getElementById("ctxStar").style.display      = type === "file" ? "block" : "none";
  document.getElementById("ctxDelete").textContent      = state.view === "trash" ? "🗑 Delete Forever" : "🗑 Move to Trash";

  menu.style.display = "block";

  // Position near cursor, keep in viewport
  const x = Math.min(e.clientX, window.innerWidth - 200);
  const y = Math.min(e.clientY, window.innerHeight - 220);
  menu.style.left = x + "px";
  menu.style.top = y + "px";
}

function ctxAction(action) {
  document.getElementById("ctxMenu").style.display = "none";
  const { type, data } = state.ctxTarget;

  if (action === "preview" && type === "file") openPreview(data);
  if (action === "download" && type === "file") downloadFile(data._id);
  if (action === "rename") openRename(type, data._id, data.displayName || data.name || data.originalName);
  if (action === "star" && type === "file") toggleStar(data._id);
  if (action === "share" && type === "file") openShareModal(data._id);
  if (action === "delete") {
    if (type === "file") deleteFile(data._id);
    else deleteFolder(data._id);
  }
}

// Close context menu on click elsewhere
document.addEventListener("click", () => {
  document.getElementById("ctxMenu").style.display = "none";
  document.getElementById("sortMenu").style.display = "none";
});

// ═══════════════════════════════════════════════════════════
// SETTINGS
// ═══════════════════════════════════════════════════════════
function openSettings() {
  document.getElementById("settingsMsg").className = "form-msg";
  document.getElementById("settingCurrPw").value = "";
  document.getElementById("settingNewPw").value = "";
  document.getElementById("settingName").value = state.user?.name || "";
  closeProfileMenu();
  openModal("settingsModal");
}

async function saveSettings() {
  const name = document.getElementById("settingName").value.trim();
  const currPw = document.getElementById("settingCurrPw").value;
  const newPw = document.getElementById("settingNewPw").value;
  const msgEl = document.getElementById("settingsMsg");
  msgEl.className = "form-msg";

  try {
    if (name && name !== state.user?.name) {
      await apiFetch("/auth/update-profile", { method: "PATCH", body: JSON.stringify({ name }) });
    }
    if (currPw && newPw) {
      await apiFetch("/auth/change-password", { method: "PATCH", body: JSON.stringify({ currentPassword: currPw, newPassword: newPw }) });
    }
    msgEl.textContent = "Changes saved!";
    msgEl.className = "form-msg success";
    await refreshUser();
    renderUserUI();
  } catch (err) {
    msgEl.textContent = err.message;
    msgEl.className = "form-msg error";
  }
}

// ═══════════════════════════════════════════════════════════
// MODAL HELPERS
// ═══════════════════════════════════════════════════════════
function openModal(id) { document.getElementById(id).classList.add("open"); }
function closeModal(id) { document.getElementById(id).classList.remove("open"); }

// Enter key for modals
document.getElementById("folderNameInput").addEventListener("keydown", (e) => { if (e.key === "Enter") createFolder(); });
document.getElementById("renameInput").addEventListener("keydown", (e) => { if (e.key === "Enter") submitRename(); });

// ═══════════════════════════════════════════════════════════
// PROFILE MENU
// ═══════════════════════════════════════════════════════════
function toggleProfileMenu() {
  document.getElementById("profileDropdown").classList.toggle("open");
}
function closeProfileMenu() {
  document.getElementById("profileDropdown").classList.remove("open");
}
document.addEventListener("click", (e) => {
  if (!e.target.closest(".profile-menu-wrap")) closeProfileMenu();
});

// ═══════════════════════════════════════════════════════════
// SIDEBAR TOGGLE (mobile)
// ═══════════════════════════════════════════════════════════
function toggleSidebar() { document.getElementById("sidebar").classList.toggle("open"); }

// ═══════════════════════════════════════════════════════════
// AUTH
// ═══════════════════════════════════════════════════════════
function logout() {
  localStorage.removeItem("cv_token");
  localStorage.removeItem("cv_user");
  window.location.href = "index.html";
}

// ═══════════════════════════════════════════════════════════
// TOAST
// ═══════════════════════════════════════════════════════════
let toastTimer;
function toast(msg, type = "info") {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = `toast ${type} show`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.classList.remove("show"); }, 3500);
}

// ═══════════════════════════════════════════════════════════
// UTILITIES
// ═══════════════════════════════════════════════════════════
function fmtSize(bytes) {
  if (!bytes) return "—";
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
  if (bytes < 1024 * 1024 * 1024) return (bytes / 1024 / 1024).toFixed(1) + " MB";
  return (bytes / 1024 / 1024 / 1024).toFixed(2) + " GB";
}

function timeAgo(date) {
  if (!date) return "—";
  const diff = (Date.now() - new Date(date)) / 1000;
  if (diff < 60) return "Just now";
  if (diff < 3600) return Math.floor(diff / 60) + "m ago";
  if (diff < 86400) return Math.floor(diff / 3600) + "h ago";
  if (diff < 604800) return Math.floor(diff / 86400) + "d ago";
  return new Date(date).toLocaleDateString();
}

function escHtml(str) {
  if (!str) return "";
  return String(str).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}

function escAttr(str) { return escHtml(str); }

function getFileIcon(mime = "", ext = "") {
  const m = (mime || "").toLowerCase();
  const e = (ext || "").toLowerCase();

  if (m.startsWith("image/")) return "🖼️";
  if (m.startsWith("video/")) return "🎬";
  if (m.startsWith("audio/")) return "🎵";
  if (m.includes("pdf")) return "📄";
  if (m.includes("word") || e === "docx" || e === "doc") return "📝";
  if (m.includes("excel") || m.includes("spreadsheet") || e === "xlsx" || e === "csv") return "📊";
  if (m.includes("powerpoint") || m.includes("presentation") || e === "pptx") return "📑";
  if (m.includes("zip") || m.includes("rar") || m.includes("tar") || m.includes("gz")) return "🗜️";
  if (m.startsWith("text/") || ["js","ts","jsx","tsx","py","java","c","cpp","go","rs","php","html","css","json","xml","yml","yaml","sh","md"].includes(e)) return "💻";
  if (e === "exe" || e === "dmg" || e === "apk") return "⚙️";
  if (m.includes("font") || ["ttf","otf","woff","woff2"].includes(e)) return "🔤";
  return "📁";
}
