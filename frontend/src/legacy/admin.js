const elements = {
  name: document.querySelector("#admin-name"),
  email: document.querySelector("#admin-email"),
  logout: document.querySelector("#logout-button"),
  tabs: [...document.querySelectorAll(".tab")],
  searchForm: document.querySelector("#search-form"),
  searchInput: document.querySelector("#search-input"),
  statusWrap: document.querySelector("#status-filter-wrap"),
  statusFilter: document.querySelector("#status-filter"),
  resultCount: document.querySelector("#result-count"),
  notice: document.querySelector("#notice"),
  table: document.querySelector("#table-shell"),
};

const state = { tab: "users", search: "", status: "", user: null };
const tabConfig = {
  users: { path: "/api/v1/admin/users", statuses: [] },
  tickets: { path: "/api/v1/admin/tickets", statuses: ["Pending", "Canceled"] },
  bookings: { path: "/api/v1/admin/bookings", statuses: ["Scheduled", "Finished", "Canceled"] },
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  let payload = {};
  if (response.status !== 204) payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) window.location.assign("/");
    throw new Error(typeof payload.detail === "string" ? payload.detail : "Không thể xử lý yêu cầu.");
  }
  return payload;
}

function cell(content, className = "") {
  const node = document.createElement("td");
  if (className) node.className = className;
  if (content instanceof Node) node.append(content); else node.textContent = content ?? "—";
  return node;
}

function identity(primary, secondary) {
  const wrap = document.createElement("span");
  const strong = document.createElement("strong");
  const small = document.createElement("small");
  strong.textContent = primary || "—";
  small.textContent = secondary || "—";
  wrap.append(strong, small);
  return wrap;
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? value : new Intl.DateTimeFormat("vi-VN", {
    dateStyle: "short", timeStyle: "short",
  }).format(date);
}

function statusBadge(label, extra = "") {
  const badge = document.createElement("span");
  badge.className = `status ${extra}`.trim();
  badge.textContent = label;
  return badge;
}

function selectControl(values, selected, onChange) {
  const select = document.createElement("select");
  values.forEach(([value, label]) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    option.selected = value === selected;
    select.append(option);
  });
  select.addEventListener("change", async () => {
    select.disabled = true;
    try { await onChange(select.value); showNotice("Đã lưu thay đổi."); await refreshAll(); }
    catch (error) { select.value = selected; showNotice(error.message, true); }
    finally { select.disabled = false; }
  });
  return select;
}

function table(headers) {
  const tableNode = document.createElement("table");
  tableNode.className = "data-table";
  const head = document.createElement("thead");
  const row = document.createElement("tr");
  headers.forEach((label) => { const th = document.createElement("th"); th.textContent = label; row.append(th); });
  head.append(row);
  const body = document.createElement("tbody");
  tableNode.append(head, body);
  return { tableNode, body };
}

function renderUsers(items) {
  const { tableNode, body } = table(["Người dùng", "Xác thực", "Role", "Trạng thái", "Ngày tạo", "Thao tác"]);
  items.forEach((user) => {
    const row = document.createElement("tr");
    row.append(cell(identity(user.name || user.email.split("@")[0], user.email), "wide"));
    row.append(cell(user.has_google ? "Google" : "Mật khẩu"));
    row.append(cell(selectControl([["user", "User"], ["admin", "Admin"]], user.role, (role) =>
      api(`/api/v1/admin/users/${encodeURIComponent(user.user_id)}`, { method: "PATCH", body: JSON.stringify({ role }) }))));
    row.append(cell(statusBadge(user.is_active ? "Hoạt động" : "Đã khóa", user.is_active ? "" : "inactive")));
    row.append(cell(formatDate(user.created_at)));
    const actions = document.createElement("div");
    actions.className = "row-actions";
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = `button ${user.is_active ? "danger" : "secondary"}`;
    toggle.textContent = user.is_active ? "Khóa" : "Mở khóa";
    toggle.addEventListener("click", async () => {
      toggle.disabled = true;
      try {
        await api(`/api/v1/admin/users/${encodeURIComponent(user.user_id)}`, {
          method: "PATCH", body: JSON.stringify({ is_active: !user.is_active }),
        });
        showNotice(user.is_active ? "Đã khóa tài khoản và thu hồi phiên đăng nhập." : "Đã mở khóa tài khoản.");
        await refreshAll();
      } catch (error) { showNotice(error.message, true); toggle.disabled = false; }
    });
    actions.append(toggle);
    row.append(cell(actions));
    body.append(row);
  });
  return tableNode;
}

function renderTickets(items) {
  const { tableNode, body } = table(["Ticket", "Khách hàng", "Nội dung", "Trạng thái", "Thời gian"]);
  items.forEach((ticket) => {
    const row = document.createElement("tr");
    row.append(cell(identity(ticket.ticket_id.slice(0, 8), ticket.email)));
    row.append(cell(identity(ticket.customer_name, ticket.customer_phone)));
    row.append(cell(identity(ticket.content, ticket.description), "wide"));
    row.append(cell(selectControl([["Pending", "Đang chờ"], ["Canceled", "Đã hủy"]], ticket.status, (status) =>
      api(`/api/v1/admin/tickets/${encodeURIComponent(ticket.ticket_id)}/status`, { method: "PATCH", body: JSON.stringify({ status }) }))));
    row.append(cell(formatDate(ticket.time || ticket.created_at)));
    body.append(row);
  });
  return tableNode;
}

function renderBookings(items) {
  const { tableNode, body } = table(["Booking", "Khách hàng", "Nội dung", "Lịch họp", "Trạng thái"]);
  items.forEach((booking) => {
    const row = document.createElement("tr");
    row.append(cell(identity(booking.booking_id.slice(0, 8), booking.email)));
    row.append(cell(identity(booking.customer_name, booking.customer_phone)));
    row.append(cell(identity(booking.reason, booking.meeting_room || booking.meeting_mode), "wide"));
    row.append(cell(identity(formatDate(booking.time), `${booking.duration_minutes} phút`)));
    row.append(cell(selectControl(
      [["Scheduled", "Đã lên lịch"], ["Finished", "Hoàn tất"], ["Canceled", "Đã hủy"]],
      booking.status,
      (status) => api(`/api/v1/admin/bookings/${encodeURIComponent(booking.booking_id)}/status`, {
        method: "PATCH", body: JSON.stringify({ status }),
      }),
    )));
    body.append(row);
  });
  return tableNode;
}

function showNotice(message, isError = false) {
  elements.notice.textContent = message;
  elements.notice.classList.toggle("is-error", isError);
  elements.notice.hidden = false;
  window.clearTimeout(showNotice.timer);
  showNotice.timer = window.setTimeout(() => { elements.notice.hidden = true; }, 4500);
}

async function loadSummary() {
  const summary = await api("/api/v1/admin/summary");
  document.querySelector("#users-count").textContent = summary.users;
  document.querySelector("#active-users-count").textContent = `${summary.active_users} đang hoạt động`;
  document.querySelector("#tickets-count").textContent = summary.tickets;
  document.querySelector("#open-tickets-count").textContent = `${summary.open_tickets} đang chờ`;
  document.querySelector("#bookings-count").textContent = summary.bookings;
  document.querySelector("#scheduled-bookings-count").textContent = `${summary.scheduled_bookings} đã lên lịch`;
}

async function loadTable() {
  elements.table.replaceChildren(Object.assign(document.createElement("div"), { className: "loading-state", textContent: "Đang tải dữ liệu…" }));
  const config = tabConfig[state.tab];
  const params = new URLSearchParams({ search: state.search, limit: "100" });
  if (state.status) params.set("status", state.status);
  try {
    const payload = await api(`${config.path}?${params}`);
    elements.resultCount.textContent = `${payload.total} kết quả`;
    if (!payload.items.length) {
      elements.table.replaceChildren(Object.assign(document.createElement("div"), { className: "empty-state", textContent: "Không có dữ liệu phù hợp." }));
      return;
    }
    const renderer = state.tab === "users" ? renderUsers : state.tab === "tickets" ? renderTickets : renderBookings;
    elements.table.replaceChildren(renderer(payload.items));
  } catch (error) {
    elements.table.replaceChildren(Object.assign(document.createElement("div"), { className: "empty-state", textContent: error.message }));
    showNotice(error.message, true);
  }
}

async function refreshAll() { await Promise.all([loadSummary(), loadTable()]); }

function selectTab(tab) {
  state.tab = tab;
  state.status = "";
  elements.statusFilter.replaceChildren(new Option("Tất cả", ""));
  tabConfig[tab].statuses.forEach((status) => elements.statusFilter.add(new Option(status, status)));
  elements.statusWrap.hidden = tab === "users";
  elements.tabs.forEach((button) => {
    const active = button.dataset.tab === tab;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-selected", String(active));
  });
  loadTable();
}

elements.tabs.forEach((button) => button.addEventListener("click", () => selectTab(button.dataset.tab)));
elements.searchForm.addEventListener("submit", (event) => { event.preventDefault(); state.search = elements.searchInput.value.trim(); loadTable(); });
elements.statusFilter.addEventListener("change", () => { state.status = elements.statusFilter.value; loadTable(); });
elements.logout.addEventListener("click", async () => { await api("/api/v1/auth/logout", { method: "POST" }); window.location.assign("/"); });

async function initialize() {
  try {
    const auth = await api("/api/v1/auth/me");
    if (!auth.authenticated) return window.location.assign("/");
    if (auth.user.role !== "admin") throw new Error("Bạn không có quyền quản trị.");
    state.user = auth.user;
    elements.name.textContent = auth.user.name || "Admin";
    elements.email.textContent = auth.user.email;
    await refreshAll();
  } catch (error) {
    elements.table.replaceChildren(Object.assign(document.createElement("div"), { className: "empty-state", textContent: error.message }));
    showNotice(error.message, true);
  }
}

initialize();
