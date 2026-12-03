const elements = {
  appShell: document.querySelector("#app-shell"),
  authLoading: document.querySelector("#auth-loading"),
  conversation: document.querySelector("#conversation"),
  welcome: document.querySelector("#welcome"),
  messageList: document.querySelector("#message-list"),
  form: document.querySelector("#message-form"),
  input: document.querySelector("#message-input"),
  send: document.querySelector("#send-button"),
  newChat: document.querySelector("#new-chat-button"),
  mobileNewChat: document.querySelector("#mobile-new-chat"),
  status: document.querySelector("#conversation-status"),
  activeAgent: document.querySelector("#active-agent-label"),
  sourceList: document.querySelector("#source-list"),
  sourceEmpty: document.querySelector("#source-empty"),
  sourceCount: document.querySelector("#source-count"),
  actionList: document.querySelector("#action-list"),
  actionEmpty: document.querySelector("#action-empty"),
  profileButton: document.querySelector("#profile-button"),
  profileDialog: document.querySelector("#profile-dialog"),
  profileCancel: document.querySelector("#profile-cancel"),
  profileError: document.querySelector("#profile-error"),
  profileName: document.querySelector("#profile-name"),
  profileEmail: document.querySelector("#profile-email"),
  profileAvatar: document.querySelector("#profile-avatar"),
  signedOutPanel: document.querySelector("#signed-out-panel"),
  signedInPanel: document.querySelector("#signed-in-panel"),
  loginTab: document.querySelector("#login-tab"),
  registerTab: document.querySelector("#register-tab"),
  loginForm: document.querySelector("#password-login-form"),
  registerForm: document.querySelector("#password-register-form"),
  googleLogin: document.querySelector("#google-login"),
  accountAvatar: document.querySelector("#account-avatar"),
  accountName: document.querySelector("#account-name"),
  accountEmail: document.querySelector("#account-email"),
  calendarStatus: document.querySelector("#calendar-status"),
  calendarConnect: document.querySelector("#calendar-connect"),
  calendarDisconnect: document.querySelector("#calendar-disconnect"),
  adminLink: document.querySelector("#admin-link"),
  logout: document.querySelector("#logout-button"),
  typingTemplate: document.querySelector("#typing-template"),
};

const agentLabels = {
  primary: "Primary Assistant",
  safety: "Safety Guardrail",
  faq: "FAQ · Chính sách",
  ticket: "Ticket Support",
  it: "IT Support",
  it_advisor: "IT Support",
  booking: "Booking Assistant",
};

const state = {
  conversationId: null,
  profile: null,
  calendarConnected: false,
  authConfigured: false,
  googleConfigured: false,
  loading: false,
  pendingMessage: null,
};

function applyAuthenticationGate() {
  const isAuthenticated = Boolean(state.profile);
  document.body.classList.remove("auth-pending");
  document.body.classList.toggle("auth-required", !isAuthenticated);
  elements.appShell.inert = !isAuthenticated;
  elements.appShell.setAttribute("aria-hidden", String(!isAuthenticated));
  elements.profileCancel.hidden = !isAuthenticated;
  if (!isAuthenticated && !elements.profileDialog.open) {
    window.setTimeout(openProfileDialog, 0);
  }
}

function updateProfileUI() {
  const profile = state.profile;
  applyAuthenticationGate();
  if (!profile) {
    elements.profileName.textContent = "Chưa đăng nhập";
    elements.profileEmail.textContent = "Đăng nhập hoặc tạo tài khoản";
    elements.profileAvatar.textContent = "U";
    elements.signedOutPanel.hidden = false;
    elements.signedInPanel.hidden = true;
    elements.logout.hidden = true;
    elements.adminLink.hidden = true;
    return;
  }
  const display = profile.name || profile.email.split("@")[0];
  elements.profileName.textContent = display;
  elements.profileEmail.textContent = profile.email;
  elements.profileAvatar.textContent = display.slice(0, 1).toUpperCase();
  elements.accountAvatar.textContent = display.slice(0, 1).toUpperCase();
  elements.accountName.textContent = display;
  elements.accountEmail.textContent = profile.email;
  elements.signedOutPanel.hidden = true;
  elements.signedInPanel.hidden = false;
  elements.logout.hidden = false;
  elements.adminLink.hidden = profile.role !== "admin";
  elements.calendarStatus.textContent = state.calendarConnected
    ? "Đã kết nối · tự động đồng bộ booking"
    : "Chưa kết nối";
  elements.calendarConnect.hidden = state.calendarConnected;
  elements.calendarDisconnect.hidden = !state.calendarConnected;
}

function openProfileDialog() {
  if (!elements.profileDialog.open) elements.profileDialog.showModal();
}

async function refreshAuthentication() {
  const response = await fetch("/api/v1/auth/me", { credentials: "same-origin" });
  const payload = await response.json();
  if (!response.ok) throw new Error(readError(payload, "Không thể kiểm tra đăng nhập."));
  state.authConfigured = Boolean(payload.configured);
  state.googleConfigured = Boolean(payload.google_configured ?? payload.configured);
  state.profile = payload.authenticated ? payload.user : null;
  state.calendarConnected = Boolean(payload.calendar?.connected);
  elements.googleLogin.classList.toggle("is-disabled", !state.googleConfigured);
  elements.googleLogin.setAttribute("aria-disabled", String(!state.googleConfigured));
  if (!state.googleConfigured) {
    elements.profileError.textContent = "Máy chủ chưa cấu hình Google OAuth.";
  }
  updateProfileUI();
  return state.profile;
}

function redirectAdminToDashboard() {
  if (state.profile?.role !== "admin" || window.location.pathname === "/admin") {
    return false;
  }
  window.location.assign("/admin");
  return true;
}

function selectAuthMode(mode) {
  const isLogin = mode === "login";
  elements.loginForm.hidden = !isLogin;
  elements.registerForm.hidden = isLogin;
  elements.loginTab.classList.toggle("is-active", isLogin);
  elements.registerTab.classList.toggle("is-active", !isLogin);
  elements.loginTab.setAttribute("aria-selected", String(isLogin));
  elements.registerTab.setAttribute("aria-selected", String(!isLogin));
  elements.profileError.textContent = "";
}

async function submitPasswordAuthentication(form, endpoint) {
  const submit = form.querySelector('button[type="submit"]');
  const data = new FormData(form);
  const password = String(data.get("password") || "");
  if (endpoint === "/api/v1/auth/register") {
    const confirmation = String(data.get("password_confirm") || "");
    if (password !== confirmation) {
      elements.profileError.textContent = "Mật khẩu nhập lại không khớp.";
      return;
    }
  }
  const body = {
    email: String(data.get("email") || ""),
    password,
  };
  const displayName = String(data.get("display_name") || "").trim();
  if (displayName) body.display_name = displayName;
  submit.disabled = true;
  elements.profileError.textContent = "";
  try {
    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(body),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(readError(payload, "Không thể xác thực tài khoản."));
    state.profile = payload.user;
    if (redirectAdminToDashboard()) return;
    state.calendarConnected = Boolean(payload.calendar?.connected);
    state.conversationId = null;
    form.reset();
    updateProfileUI();
    await createConversation();
    elements.profileDialog.close();
  } catch (error) {
    elements.profileError.textContent = error.message;
  } finally {
    submit.disabled = false;
  }
}

async function createConversation() {
  if (!state.profile) return null;
  setStatus("Đang tạo phiên…");
  const response = await fetch("/api/v1/conversations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    body: JSON.stringify({}),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(readError(payload, "Không thể tạo phiên trò chuyện."));
  state.conversationId = payload.conversation_id;
  setStatus("Sẵn sàng");
  return state.conversationId;
}

function readError(payload, fallback) {
  if (typeof payload?.detail === "string") return payload.detail;
  if (Array.isArray(payload?.detail) && payload.detail[0]?.msg) return payload.detail[0].msg;
  return fallback;
}

function setStatus(label) {
  elements.status.textContent = label;
}

function setLoading(value) {
  state.loading = value;
  elements.send.disabled = value || !elements.input.value.trim();
  elements.input.disabled = value;
  setStatus(value ? "Đang xử lý…" : "Sẵn sàng");
}

function updateComposer() {
  elements.input.style.height = "auto";
  elements.input.style.height = `${Math.min(elements.input.scrollHeight, 150)}px`;
  elements.send.disabled = state.loading || !elements.input.value.trim();
}

function hideWelcome() {
  elements.welcome.hidden = true;
}

function showWelcome() {
  elements.welcome.hidden = false;
}

function currentTime() {
  return new Intl.DateTimeFormat("vi-VN", { hour: "2-digit", minute: "2-digit" }).format(new Date());
}

function makeIcon(path) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const pathElement = document.createElementNS("http://www.w3.org/2000/svg", "path");
  pathElement.setAttribute("d", path);
  svg.append(pathElement);
  return svg;
}

function addUserMessage(text) {
  hideWelcome();
  const row = document.createElement("article");
  row.className = "message-row user-row";
  row.innerHTML = '<span class="message-avatar">Bạn</span>';
  const content = document.createElement("div");
  content.className = "message-content";
  const meta = document.createElement("div");
  meta.className = "message-meta";
  const strong = document.createElement("strong");
  strong.textContent = "Bạn";
  const time = document.createElement("span");
  time.textContent = currentTime();
  meta.append(strong, time);
  const card = document.createElement("div");
  card.className = "message-card";
  card.textContent = text;
  content.append(meta, card);
  row.prepend(content);
  elements.messageList.append(row);
  scrollToLatest();
}

function addAssistantMessage(payload, isError = false) {
  hideWelcome();
  const agent = payload.agent || "primary";
  const row = document.createElement("article");
  row.className = "message-row assistant-row";
  const avatar = document.createElement("span");
  avatar.className = "message-avatar";
  avatar.textContent = agent === "primary" ? "AI" : agent.slice(0, 2).toUpperCase();
  const content = document.createElement("div");
  content.className = "message-content";
  const meta = document.createElement("div");
  meta.className = "message-meta";
  const name = document.createElement("strong");
  name.textContent = agentLabels[agent] || agent;
  const tag = document.createElement("span");
  tag.className = "agent-tag";
  tag.textContent = isError ? "Thông báo" : "Agent";
  const time = document.createElement("span");
  time.textContent = currentTime();
  meta.append(name, tag, time);
  const card = document.createElement("div");
  card.className = "message-card";
  card.textContent = payload.streaming ? "" : payload.reply || "Không có nội dung phản hồi.";
  content.append(meta, card);

  row.append(avatar, content);
  elements.messageList.append(row);
  const message = { row, avatar, content, name, tag, card };
  if (!payload.streaming) completeAssistantMessage(message, payload, isError);
  else {
    elements.activeAgent.textContent = agentLabels[agent] || "Primary Assistant";
    updateAgentNavigation(agent);
    scrollToLatest();
  }
  return message;
}

function appendAssistantDelta(message, delta) {
  message.card.textContent += delta;
  scrollToLatest();
}

function completeAssistantMessage(message, payload, isError = false) {
  const agent = payload.agent || "primary";
  message.avatar.textContent = agent === "primary" ? "AI" : agent.slice(0, 2).toUpperCase();
  message.name.textContent = agentLabels[agent] || agent;
  message.tag.textContent = isError ? "Thông báo" : "Agent";
  if (payload.reply) {
    message.card.textContent = payload.reply;
  } else if (!message.card.textContent) {
    message.card.textContent = "Không có nội dung phản hồi.";
  }

  const references = Array.isArray(payload.references) ? payload.references : [];
  if (references.length) message.content.append(buildInlineReferences(references));
  if (payload.table) {
    const summary = message.card.textContent.split(/\r?\n/, 1)[0];
    message.card.textContent = summary;
    message.content.append(buildDataTable(payload.table));
  }
  const actions = Array.isArray(payload.actions) ? payload.actions : [];
  if (actions.length) message.content.append(buildInlineActions(actions));
  const questions = Array.isArray(payload.questions) ? payload.questions : [];
  if (questions.length) {
    message.content.append(buildQuestionForm(questions, payload.question_action));
  }
  if (payload.approval) {
    message.content.append(buildApprovalForm(payload.approval));
  }

  elements.activeAgent.textContent = agentLabels[agent] || "Primary Assistant";
  updateAgentNavigation(agent);
  updateInspector(references, actions);
  scrollToLatest();
}

async function submitApprovalDecision(approval, approved) {
  addUserMessage(approved ? "Đã xác nhận thực hiện thao tác" : "Không thực hiện thao tác");
  setLoading(true);
  const typing = showTyping();
  let streamedMessage = null;
  try {
    const response = await fetch(
      `/api/v1/approvals/${encodeURIComponent(approval.approval_id)}/decision`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          decision: approved ? "approved" : "rejected",
          action_hash: approval.action_hash,
        }),
      },
    );
    if (!response.ok) {
      let payload = null;
      try { payload = await response.json(); } catch (_) { /* proxy fallback below */ }
      throw new Error(readError(payload, "Không thể gửi quyết định phê duyệt."));
    }
    await waitForRun(approval.run_id, async (event, payload) => {
      if (event === "metadata") {
        typing.remove();
        streamedMessage ||= addAssistantMessage({ ...payload, reply: "", streaming: true });
      } else if (event === "delta") {
        typing.remove();
        streamedMessage ||= addAssistantMessage({ agent: "primary", reply: "", streaming: true });
        appendAssistantDelta(streamedMessage, payload.content || "");
      } else if (event === "done") {
        typing.remove();
        streamedMessage ||= addAssistantMessage({
          ...payload,
          reply: payload.reply || "",
          streaming: true,
        });
        completeAssistantMessage(streamedMessage, payload);
      }
    }, Number(approval.last_event_id) || 0);
    return true;
  } catch (error) {
    typing.remove();
    addAssistantMessage({
      agent: "primary",
      references: [],
      actions: [],
      reply: `Không thể xử lý quyết định: ${error.message}`,
    }, true);
    return false;
  } finally {
    setLoading(false);
  }
}

function buildApprovalForm(approval) {
  const form = document.createElement("form");
  form.className = "question-form approval-form";

  const heading = document.createElement("div");
  heading.className = "question-form-heading";
  const title = document.createElement("strong");
  title.textContent = approval.title || "Xác nhận thao tác";
  const badge = document.createElement("span");
  badge.textContent = "Cần phê duyệt";
  heading.append(title, badge);
  form.append(heading);

  const summary = Array.isArray(approval.summary) ? approval.summary : [];
  const list = document.createElement("dl");
  list.className = "approval-summary";
  summary.forEach((item) => {
    const term = document.createElement("dt");
    term.textContent = item.label || "Thông tin";
    const value = document.createElement("dd");
    value.textContent = item.type === "datetime"
      ? new Date(item.value).toLocaleString("vi-VN")
      : item.value || "—";
    list.append(term, value);
  });
  form.append(list);

  const controls = document.createElement("div");
  controls.className = "approval-actions";
  const reject = document.createElement("button");
  reject.type = "button";
  reject.className = "approval-reject";
  reject.textContent = "Không thực hiện";
  const approve = document.createElement("button");
  approve.type = "submit";
  approve.className = "question-submit";
  approve.textContent = "Xác nhận thực hiện";
  controls.append(reject, approve);
  form.append(controls);

  const submitDecision = async (approved) => {
    if (state.loading || form.classList.contains("is-submitted")) return;
    form.classList.add("is-submitted");
    controls.querySelectorAll("button").forEach((button) => { button.disabled = true; });
    const succeeded = approval.approval_id
      ? await submitApprovalDecision(approval, approved)
      : await sendMessage(
        JSON.stringify({ ...(approval.payload || {}), action: approval.action, approved }),
        approved ? "Đã xác nhận thực hiện thao tác" : "Không thực hiện thao tác",
      );
    if (!succeeded) {
      form.classList.remove("is-submitted");
      controls.querySelectorAll("button").forEach((button) => { button.disabled = false; });
    }
  };
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    submitDecision(true);
  });
  reject.addEventListener("click", () => submitDecision(false));
  return form;
}

function buildDataTable(data) {
  const columns = Array.isArray(data?.columns) ? data.columns : [];
  const rows = Array.isArray(data?.rows) ? data.rows : [];
  const wrapper = document.createElement("div");
  wrapper.className = "message-table-wrap";
  wrapper.setAttribute("role", "region");
  wrapper.setAttribute("aria-label", data?.caption || "Danh sách cuộc họp");
  wrapper.tabIndex = 0;

  const table = document.createElement("table");
  table.className = "message-table";
  if (data?.caption) {
    const caption = document.createElement("caption");
    caption.textContent = data.caption;
    table.append(caption);
  }
  const head = document.createElement("thead");
  const headerRow = document.createElement("tr");
  columns.forEach((column) => {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = column.label || column.key || "";
    headerRow.append(cell);
  });
  head.append(headerRow);
  table.append(head);

  const body = document.createElement("tbody");
  rows.forEach((row) => {
    const tableRow = document.createElement("tr");
    columns.forEach((column) => {
      const cell = document.createElement("td");
      const value = String(row?.[column.key] ?? "—");
      if (/^https?:\/\//i.test(value) && isSafeUrl(value)) {
        const link = document.createElement("a");
        link.href = value;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "Mở liên kết";
        cell.append(link);
      } else {
        cell.textContent = value;
      }
      tableRow.append(cell);
    });
    body.append(tableRow);
  });
  table.append(body);
  wrapper.append(table);
  return wrapper;
}

function buildInlineReferences(references) {
  const container = document.createElement("div");
  container.className = "inline-references";
  references.slice(0, 4).forEach((reference, index) => {
    const pill = document.createElement(reference.url ? "a" : "span");
    pill.className = "reference-pill";
    if (reference.url) {
      pill.href = reference.url;
      pill.target = "_blank";
      pill.rel = "noopener noreferrer";
    }
    pill.append(makeIcon("M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4Z M8 20a3 3 0 0 1 3-3h8"));
    const source = reference.source || reference.title || "Nguồn tham khảo";
    const label = reference.page ? `${source} · tr. ${reference.page}` : source;
    pill.append(document.createTextNode(`[${index + 1}] ${label}`));
    container.append(pill);
  });
  return container;
}

function buildInlineActions(actions) {
  const container = document.createElement("div");
  container.className = "inline-actions";
  actions.forEach((action) => {
    const hasUrl = action.url && isSafeUrl(action.url);
    const pill = document.createElement(hasUrl ? "a" : "span");
    pill.className = "action-pill";
    if (hasUrl) {
      pill.href = action.url;
      pill.target = "_blank";
      pill.rel = "noopener noreferrer";
    }
    pill.textContent = `${hasUrl ? "↗" : "✓"} ${action.label || friendlyAction(action.type)}`;
    container.append(pill);
  });
  return container;
}

function buildQuestionForm(questions, action) {
  const form = document.createElement("form");
  form.className = "question-form";
  const heading = document.createElement("div");
  heading.className = "question-form-heading";
  const title = document.createElement("strong");
  const isBooking = ["create_booking", "update_booking"].includes(action);
  title.textContent = isBooking ? "Thông tin đặt lịch" : "Thông tin tạo ticket";
  const progress = document.createElement("span");
  progress.textContent = `${questions.filter((question) => question.required).length} mục bắt buộc`;
  heading.append(title, progress);
  form.append(heading);

  const formId = `questions-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  const fields = new Map();
  questions.forEach((question, index) => {
    const group = document.createElement("div");
    group.className = "question-group";
    const label = document.createElement("label");
    const inputId = `${formId}-${question.id}`;
    label.htmlFor = inputId;
    const number = document.createElement("span");
    number.textContent = String(index + 1);
    const labelText = document.createElement("strong");
    labelText.textContent = question.prompt || question.label || question.id;
    label.append(number, labelText);
    if (!question.required) {
      const optional = document.createElement("small");
      optional.textContent = "Không bắt buộc";
      label.append(optional);
    }
    group.append(label);

    let input;
    if (question.type === "textarea") input = document.createElement("textarea");
    else if (question.type === "select") input = document.createElement("select");
    else input = document.createElement("input");
    input.id = inputId;
    input.name = question.id;
    if (input.tagName === "INPUT") {
      input.type = ["tel", "date", "time", "url", "hidden", "number"].includes(question.type)
        ? question.type
        : "text";
    }
    input.placeholder = question.placeholder || "";
    input.required = Boolean(question.required);
    if (question.pattern) input.pattern = question.pattern;
    if (question.step) input.step = String(question.step);
    if (question.min != null) input.min = String(question.min);
    if (question.max != null) input.max = String(question.max);
    if (question.max_length) input.maxLength = question.max_length;
    if (question.type === "date") input.min = toLocalDateValue(new Date());
    if (question.id === "phone") input.maxLength = 32;

    const options = Array.isArray(question.options) ? question.options : [];
    if (input.tagName === "SELECT") {
      if (!question.value) {
        const placeholder = document.createElement("option");
        placeholder.value = "";
        placeholder.textContent = "Vui lòng chọn";
        placeholder.disabled = true;
        placeholder.selected = true;
        input.append(placeholder);
      }
      options.forEach((option) => {
        const item = document.createElement("option");
        item.value = typeof option === "object" ? option.value : option;
        item.textContent = typeof option === "object" ? option.label : option;
        if (question.id === "calendar_provider" && item.value === "google") {
          item.textContent += state.calendarConnected ? " · đã kết nối" : " · chưa kết nối";
        }
        input.append(item);
      });
    } else if (options.length) {
      const optionList = document.createElement("div");
      optionList.className = "question-options";
      options.forEach((option) => {
        const button = document.createElement("button");
        button.type = "button";
        const value = typeof option === "object" ? option.value : option;
        button.textContent = typeof option === "object" ? option.label : option;
        button.addEventListener("click", () => {
          input.value = value;
          optionList.querySelectorAll("button").forEach((item) => item.classList.remove("is-selected"));
          button.classList.add("is-selected");
          input.focus();
        });
        optionList.append(button);
      });
      group.append(optionList);
    }
    input.value = question.value || "";
    if (question.type === "hidden") group.hidden = true;
    group.append(input);
    const error = document.createElement("p");
    error.className = "question-error";
    error.id = `${inputId}-error`;
    error.setAttribute("role", "alert");
    error.setAttribute("aria-live", "polite");
    error.textContent = question.error || "";
    error.hidden = !question.error;
    input.setAttribute("aria-describedby", error.id);
    if (question.error) {
      input.setAttribute("aria-invalid", "true");
      group.classList.add("has-error");
    }
    group.append(error);
    fields.set(question.id, { group, input, question, error });
    form.append(group);
  });

  const setFieldError = (field, message) => {
    if (!field) return;
    field.input.setCustomValidity(message || "");
    field.input.setAttribute("aria-invalid", message ? "true" : "false");
    field.group.classList.toggle("has-error", Boolean(message));
    field.error.textContent = message || "";
    field.error.hidden = !message;
  };

  fields.forEach((field) => {
    field.input.addEventListener("invalid", () => {
      const message = field.input.validationMessage || "Vui lòng kiểm tra lại giá trị này.";
      setFieldError(field, message);
    });
    field.input.addEventListener("input", () => setFieldError(field, ""));
    field.input.addEventListener("change", () => setFieldError(field, ""));
  });

  const updateConditionalFields = () => {
    let requiredCount = 0;
    fields.forEach(({ group, input, question }) => {
      if (question.type === "hidden") {
        group.hidden = true;
        input.disabled = false;
        input.required = false;
        return;
      }
      const condition = question.show_when;
      const visible = !condition
        || fields.get(condition.field)?.input.value === condition.equals;
      group.hidden = !visible;
      input.disabled = !visible;
      input.required = visible && Boolean(question.required);
      if (!visible) setFieldError(fields.get(question.id), "");
      if (input.required) requiredCount += 1;
    });
    progress.textContent = `${requiredCount} mục bắt buộc`;
  };
  fields.get("meeting_mode")?.input.addEventListener("change", updateConditionalFields);
  updateConditionalFields();

  const dateInput = fields.get("booking_date")?.input;
  const timeInput = fields.get("booking_time")?.input;
  const updateBookingTimeMinimum = () => {
    if (!dateInput || !timeInput) return;
    const today = toLocalDateValue(new Date());
    if (dateInput.value === today) {
      const now = new Date();
      timeInput.min = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
    } else {
      timeInput.removeAttribute("min");
    }
    setFieldError(fields.get("booking_time"), "");
  };
  dateInput?.addEventListener("change", updateBookingTimeMinimum);
  updateBookingTimeMinimum();

  const submit = document.createElement("button");
  submit.className = "question-submit";
  submit.type = "submit";
  submit.textContent = "Gửi thông tin";
  form.append(submit);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (state.loading) return;
    let selectedBookingTime = null;
    if (isBooking) {
      selectedBookingTime = parseLocalBookingTime(dateInput.value, timeInput.value);
      const now = new Date();
      const isPast = Boolean(selectedBookingTime && selectedBookingTime <= now);
      const invalid = !selectedBookingTime || isPast;
      console.info("[BookingTimeValidation]", {
        dateValue: dateInput.value,
        timeValue: timeInput.value,
        selectedLocal: selectedBookingTime?.toString() || null,
        selectedISO: selectedBookingTime?.toISOString() || null,
        nowLocal: now.toString(),
        nowISO: now.toISOString(),
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        timezoneOffsetMinutes: now.getTimezoneOffset(),
        parsed: Boolean(selectedBookingTime),
        isPast,
        invalid,
      });
      let bookingTimeError = "";
      if (dateInput.value && timeInput.value && !selectedBookingTime) {
        bookingTimeError = "Ngày hoặc giờ đã chọn không hợp lệ. Vui lòng chọn lại.";
      } else if (isPast) {
        bookingTimeError = "Vui lòng chọn thời gian trong tương lai.";
      }
      setFieldError(fields.get("booking_time"), bookingTimeError);
    }
    if (!form.reportValidity()) {
      form.querySelector(":invalid")?.focus();
      return;
    }
    const values = Object.fromEntries(new FormData(form).entries());
    const summary = questions
      .map((question) => {
        if (question.type === "hidden") return null;
        const value = values[question.id];
        if (!value) return null;
        const option = question.options?.find((item) => (
          typeof item === "object" ? item.value === value : item === value
        ));
        const display = option && typeof option === "object" ? option.label : value;
        return `${question.label}: ${display}`;
      })
      .filter(Boolean)
      .join("\n");
    const payload = action ? { action } : {};
    Object.entries(values).forEach(([key, value]) => {
      const normalized = String(value).trim();
      if (normalized) payload[key] = normalized;
    });
    if (isBooking) {
      payload.time = selectedBookingTime.toISOString();
      delete payload.booking_date;
      delete payload.booking_time;
    }

    form.classList.add("is-submitted");
    form.querySelectorAll("button, input, textarea, select").forEach((control) => {
      control.disabled = true;
    });
    submit.textContent = "Đã gửi thông tin";
    const succeeded = await sendMessage(
      JSON.stringify(payload),
      summary || (isBooking ? "Đã điền thông tin đặt lịch" : "Đã trả lời thông tin ticket"),
    );
    if (!succeeded) {
      form.classList.remove("is-submitted");
      form.querySelectorAll("button, input, textarea, select").forEach((control) => {
        control.disabled = false;
      });
      updateConditionalFields();
      submit.textContent = isBooking ? "Thử đặt lịch lại" : "Thử tạo ticket lại";
    }
  });

  return form;
}

function toLocalDateValue(date) {
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 10);
}

function parseLocalBookingTime(dateValue, timeValue) {
  const dateParts = dateValue.split("-").map(Number);
  const timeParts = timeValue.split(":").map(Number);
  if (dateParts.length !== 3 || timeParts.length < 2) return null;
  if ([...dateParts, ...timeParts].some((part) => !Number.isInteger(part))) return null;
  const [year, month, day] = dateParts;
  const [hour, minute] = timeParts;
  const selected = new Date(year, month - 1, day, hour, minute, 0, 0);
  const matchesInput = selected.getFullYear() === year
    && selected.getMonth() === month - 1
    && selected.getDate() === day
    && selected.getHours() === hour
    && selected.getMinutes() === minute;
  return matchesInput ? selected : null;
}

function friendlyAction(type = "") {
  return type.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function updateInspector(references, actions) {
  elements.sourceList.replaceChildren();
  elements.sourceCount.textContent = String(references.length);
  elements.sourceEmpty.hidden = references.length > 0;
  references.forEach((reference) => elements.sourceList.append(buildSourceCard(reference)));

  elements.actionList.replaceChildren();
  elements.actionEmpty.hidden = actions.length > 0;
  actions.forEach((action) => {
    const card = document.createElement("div");
    card.className = "action-card";
    const check = document.createElement("span");
    check.textContent = "✓";
    const detail = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = action.label || friendlyAction(action.type || "action");
    const id = document.createElement("small");
    id.textContent = action.id || action.reference || "Đã hoàn tất";
    detail.append(title, id);
    card.append(check, detail);
    elements.actionList.append(card);
  });
}

function buildSourceCard(reference) {
  const card = document.createElement("div");
  card.className = "source-card";
  const header = document.createElement("div");
  header.className = "source-card-header";
  const type = document.createElement("span");
  type.className = `source-type${reference.url ? " web" : ""}`;
  type.textContent = reference.url ? "WEB" : "PDF";
  const content = document.createElement("div");
  const title = document.createElement("strong");
  title.textContent = reference.source || reference.title || "Nguồn tham khảo";
  const detail = document.createElement("small");
  detail.textContent = reference.page ? `Trang ${reference.page}` : reference.url || "Nguồn trực tuyến";
  content.append(title, detail);

  if (reference.url && isSafeUrl(reference.url)) {
    const link = document.createElement("a");
    link.href = reference.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.append(content);
    header.append(type, link);
  } else {
    header.append(type, content);
  }
  card.append(header);
  if (typeof reference.score === "number") {
    const score = document.createElement("div");
    score.className = "source-score";
    const fill = document.createElement("i");
    fill.style.width = `${Math.max(4, Math.min(100, reference.score * 100))}%`;
    score.append(fill);
    card.append(score);
  }
  return card;
}

function isSafeUrl(value) {
  try {
    const url = new URL(value, window.location.origin);
    return url.protocol === "https:" || url.protocol === "http:";
  } catch (_) {
    return false;
  }
}

function updateAgentNavigation(agent) {
  document.querySelectorAll(".agent-item").forEach((item) => item.classList.remove("is-active"));
  const index = { primary: 0, faq: 1, ticket: 2, it: 3, it_advisor: 3, booking: 4 }[agent] ?? 0;
  document.querySelectorAll(".agent-item")[index]?.classList.add("is-active");
}

function showTyping() {
  hideWelcome();
  const node = elements.typingTemplate.content.firstElementChild.cloneNode(true);
  elements.messageList.append(node);
  scrollToLatest();
  return node;
}

function scrollToLatest() {
  requestAnimationFrame(() => {
    elements.conversation.scrollTop = elements.conversation.scrollHeight;
  });
}

async function readEventStream(response, onEvent) {
  if (!response.body) throw new Error("Trình duyệt không hỗ trợ streaming response.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalPayload = null;
  let lastEventId = 0;

  async function dispatch(block) {
    let event = "message";
    const dataLines = [];
    block.split(/\r?\n/).forEach((line) => {
      if (line.startsWith("id:")) lastEventId = Number(line.slice(3).trim()) || lastEventId;
      if (line.startsWith("event:")) event = line.slice(6).trim();
      if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
    });
    if (!dataLines.length) return;
    const payload = JSON.parse(dataLines.join("\n"));
    const eventPayload = lastEventId
      ? {
        ...payload,
        last_event_id: lastEventId,
        ...(payload.approval
          ? { approval: { ...payload.approval, last_event_id: lastEventId } }
          : {}),
      }
      : payload;
    if (event === "error") throw new Error(eventPayload.detail || "Không thể xử lý yêu cầu.");
    await onEvent(event, eventPayload);
    if (event === "done") finalPayload = eventPayload;
  }

  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    buffer = buffer.replaceAll("\r\n", "\n");
    let boundary = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      await dispatch(block);
      boundary = buffer.indexOf("\n\n");
    }
    if (done) break;
  }
  if (buffer.trim()) await dispatch(buffer);
  return { finalPayload, lastEventId };
}

async function waitForRun(runId, onEvent, initialLastEventId = 0) {
  let lastEventId = initialLastEventId;
  for (let attempt = 0; attempt < 180; attempt += 1) {
    const headers = { Accept: "text/event-stream" };
    if (lastEventId) headers["Last-Event-ID"] = String(lastEventId);
    const response = await fetch(`/api/v1/runs/${runId}/events`, { headers });
    if (!response.ok) {
      let payload = null;
      try { payload = await response.json(); } catch (_) { /* proxy fallback below */ }
      throw new Error(readError(payload, "Không thể đọc trạng thái xử lý."));
    }
    const streamed = await readEventStream(response, onEvent);
    lastEventId = Math.max(lastEventId, streamed.lastEventId);
    if (streamed.finalPayload) return streamed.finalPayload;
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error("Yêu cầu xử lý quá thời gian chờ.");
}

async function requestReply(text, onEvent, allowRetry = true, requestIds = null) {
  if (!state.conversationId) await createConversation();
  const ids = requestIds || {
    idempotencyKey: crypto.randomUUID(),
    correlationId: crypto.randomUUID(),
  };
  const response = await fetch(`/api/v1/conversations/${state.conversationId}/messages`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      "Idempotency-Key": ids.idempotencyKey,
      "X-Correlation-ID": ids.correlationId,
    },
    body: JSON.stringify({ message: text }),
  });
  if (response.status === 404 && allowRetry) {
    state.conversationId = null;
    await createConversation();
    return requestReply(text, onEvent, false, ids);
  }
  if (!response.ok) {
    let payload = null;
    try {
      payload = await response.json();
    } catch (_) {
      // The fallback below covers non-JSON proxy and server errors.
    }
    throw new Error(readError(payload, "Không thể gửi yêu cầu."));
  }
  const accepted = await response.json();
  if (!accepted.run_id) throw new Error("Máy chủ không trả về mã xử lý.");
  return waitForRun(accepted.run_id, onEvent);
}

async function sendMessage(forcedText, displayText = null) {
  const text = (forcedText ?? elements.input.value).trim();
  if (!text || state.loading) return;
  if (!state.profile) {
    state.pendingMessage = text;
    openProfileDialog();
    return;
  }

  elements.input.value = "";
  updateComposer();
  document.querySelectorAll(".question-form:not(.is-submitted)").forEach((form) => {
    form.classList.add("is-expired");
    form.querySelectorAll("button, input, textarea, select").forEach((control) => {
      control.disabled = true;
    });
  });
  addUserMessage((displayText ?? text).trim());
  setLoading(true);
  const typing = showTyping();
  let streamedMessage = null;
  let succeeded = false;
  try {
    await requestReply(text, async (event, payload) => {
      if (event === "metadata") {
        typing.remove();
        streamedMessage ||= addAssistantMessage({ ...payload, reply: "", streaming: true });
      } else if (event === "delta") {
        typing.remove();
        streamedMessage ||= addAssistantMessage({ agent: "primary", reply: "", streaming: true });
        appendAssistantDelta(streamedMessage, payload.content || "");
        await new Promise((resolve) => setTimeout(resolve, 0));
      } else if (event === "done") {
        typing.remove();
        streamedMessage ||= addAssistantMessage({
          ...payload,
          reply: payload.reply || "",
          streaming: true,
        });
        completeAssistantMessage(streamedMessage, payload);
      }
    });
    succeeded = true;
  } catch (error) {
    typing.remove();
    const payload = { agent: "primary", references: [], actions: [] };
    if (streamedMessage) {
      streamedMessage.card.textContent = `Không thể xử lý yêu cầu: ${error.message}`;
      completeAssistantMessage(streamedMessage, payload, true);
    } else {
      addAssistantMessage({ ...payload, reply: `Không thể xử lý yêu cầu: ${error.message}` }, true);
    }
  } finally {
    setLoading(false);
    elements.input.focus();
  }
  return succeeded;
}

async function resetConversation() {
  if (state.loading) return;
  state.conversationId = null;
  elements.messageList.replaceChildren();
  updateInspector([], []);
  elements.activeAgent.textContent = agentLabels.primary;
  updateAgentNavigation("primary");
  showWelcome();
  if (state.profile) {
    try {
      await createConversation();
    } catch (error) {
      setStatus("Không thể tạo phiên");
    }
  } else {
    openProfileDialog();
  }
  elements.input.focus();
}

elements.form.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage();
});

elements.input.addEventListener("input", updateComposer);
elements.input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    sendMessage();
  }
});

document.querySelectorAll("[data-prompt]").forEach((button) => {
  button.addEventListener("click", () => sendMessage(button.dataset.prompt));
});

elements.newChat.addEventListener("click", resetConversation);
elements.mobileNewChat.addEventListener("click", resetConversation);
elements.profileButton.addEventListener("click", openProfileDialog);
elements.profileCancel.addEventListener("click", () => {
  if (state.profile) elements.profileDialog.close();
});
elements.profileDialog.addEventListener("cancel", (event) => {
  if (!state.profile) event.preventDefault();
});
elements.loginTab.addEventListener("click", () => selectAuthMode("login"));
elements.registerTab.addEventListener("click", () => selectAuthMode("register"));
elements.loginForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submitPasswordAuthentication(elements.loginForm, "/api/v1/auth/login");
});
elements.registerForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submitPasswordAuthentication(elements.registerForm, "/api/v1/auth/register");
});
elements.googleLogin.addEventListener("click", (event) => {
  if (!state.googleConfigured) {
    event.preventDefault();
    elements.profileError.textContent = "Máy chủ chưa cấu hình Google OAuth.";
  }
});
elements.calendarDisconnect.addEventListener("click", async () => {
  elements.calendarDisconnect.disabled = true;
  try {
    const response = await fetch("/api/v1/auth/google/calendar", {
      method: "DELETE",
      credentials: "same-origin",
    });
    if (!response.ok) throw new Error("Không thể ngắt kết nối Google Calendar.");
    state.calendarConnected = false;
    updateProfileUI();
  } catch (error) {
    elements.profileError.textContent = error.message;
  } finally {
    elements.calendarDisconnect.disabled = false;
  }
});
elements.logout.addEventListener("click", async () => {
  const response = await fetch("/api/v1/auth/logout", {
    method: "POST",
    credentials: "same-origin",
  });
  if (!response.ok) {
    elements.profileError.textContent = "Không thể đăng xuất.";
    return;
  }
  state.profile = null;
  state.calendarConnected = false;
  state.conversationId = null;
  elements.messageList.replaceChildren();
  updateInspector([], []);
  showWelcome();
  updateProfileUI();
});

async function initializeAuthentication() {
  const query = new URLSearchParams(window.location.search);
  const authError = query.get("auth_error");
  if (authError) elements.profileError.textContent = authError;
  try {
    await refreshAuthentication();
    if (redirectAdminToDashboard()) return;
    if (state.profile) await createConversation();
  } catch (error) {
    elements.profileError.textContent = error.message;
    state.profile = null;
    updateProfileUI();
  }
  if (window.location.search) {
    window.history.replaceState({}, document.title, window.location.pathname);
  }
  if (
    !state.profile
    || authError
    || query.get("auth") === "success"
    || query.get("calendar") === "connected"
  ) {
    window.setTimeout(openProfileDialog, 150);
  }
}

updateComposer();
initializeAuthentication();
