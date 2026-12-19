/**
 * LabFlow 工作台交互。
 * 页面由 Jinja2 输出，本文件负责通过 JSON API 读取数据并更新各视图。
 */
(function () {
  "use strict";

  const shell = document.querySelector(".app-shell");
  if (!shell) {
    return;
  }
  const api = window.LabFlowAPI;
  const isAdmin = shell.dataset.role === "admin";
  const $ = function (selector, root) {
    return (root || document).querySelector(selector);
  };
  const $$ = function (selector, root) {
    return Array.from((root || document).querySelectorAll(selector));
  };

  const state = {
    dashboard: null,
    equipment: [],
    borrows: [],
    consumables: [],
    transactions: [],
    logs: [],
    categories: new Set(),
    view: "overview",
  };

  const VIEW_META = {
    overview: { title: "工作台", eyebrow: "LABFLOW / 工作台" },
    equipment: { title: isAdmin ? "设备管理" : "设备借用", eyebrow: "RESOURCES / 设备台账" },
    borrows: { title: isAdmin ? "借用审批" : "我的借用", eyebrow: "WORKFLOW / 借用流转" },
    consumables: { title: isAdmin ? "耗材库存" : "耗材查询", eyebrow: "CONSUMABLES / 库存查询" },
    transactions: { title: "库存流水", eyebrow: "LEDGER / 库存流水" },
    logs: { title: "操作日志", eyebrow: "AUDIT / 操作日志" },
  };

  const STATUS = {
    pending: { label: "待审批", tone: "amber" },
    approved: { label: "已通过 · 待借出", tone: "blue" },
    borrowed: { label: "借用中", tone: "violet" },
    returned: { label: "已归还", tone: "green" },
    rejected: { label: "已驳回", tone: "red" },
    cancelled: { label: "已取消", tone: "gray" },
  };

  const ACTION_LABELS = {
    user_registered: "注册学生账号",
    equipment_created: "新增设备",
    equipment_updated: "修改设备",
    consumable_created: "新增耗材",
    consumable_updated: "修改耗材资料",
    stock_in: "耗材入库",
    stock_out: "耗材出库",
    borrow_request_created: "提交借用申请",
    borrow_request_approved: "审批通过",
    borrow_request_rejected: "驳回申请",
    borrow_request_cancelled: "取消申请",
    equipment_checked_out: "办理设备借出",
    equipment_returned: "归还设备",
    seed_demo_data: "写入演示数据",
  };

  function escapeHtml(value) {
    return String(value === null || value === undefined ? "" : value).replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }[char];
    });
  }

  function money(value) {
    const number = Number(value || 0);
    return Number.isFinite(number) ? number.toFixed(2) : "0.00";
  }

  function formatDateTime(value) {
    if (!value) {
      return "—";
    }
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
      return String(value).replace("T", " ").slice(0, 16);
    }
    return new Intl.DateTimeFormat("zh-CN", {
      year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", hour12: false,
    }).format(date).replace(/\//g, "-");
  }

  function formatShortDate(value) {
    const text = formatDateTime(value);
    return text.replace(/^\d{4}-/, "");
  }

  function localInputValue(date) {
    const pad = function (number) { return String(number).padStart(2, "0"); };
    return date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate()) +
      "T" + pad(date.getHours()) + ":" + pad(date.getMinutes());
  }

  function toast(message, type) {
    const container = $("#toast-container");
    if (!container) {
      return;
    }
    const item = document.createElement("div");
    item.className = "toast toast-" + (type || "success");
    item.textContent = message;
    container.appendChild(item);
    window.setTimeout(function () { item.classList.add("toast-leaving"); }, 3200);
    window.setTimeout(function () { item.remove(); }, 3650);
  }

  function errorMessage(error) {
    return (error && error.message) || "操作失败，请稍后重试。";
  }

  function statusBadge(status, overdue) {
    const info = STATUS[status] || { label: status, tone: "gray" };
    if (status === "borrowed" && overdue) {
      return '<span class="badge badge-red">借用中 · 已超期</span>';
    }
    return '<span class="badge badge-' + info.tone + '">' + escapeHtml(info.label) + "</span>";
  }

  function equipmentName(id) {
    const item = state.equipment.find(function (entry) { return entry.id === id; });
    return item ? item.name : "设备 #" + id;
  }

  function emptyBlock(title, hint) {
    return '<div class="empty-state"><div class="empty-glyph" aria-hidden="true">◇</div><strong>' +
      escapeHtml(title) + "</strong><p>" + escapeHtml(hint || "") + "</p></div>";
  }

  /* ------------------------------ 工作台 ------------------------------ */

  function renderDashboard() {
    const data = state.dashboard || {};
    const cards = isAdmin
      ? [
          { label: "在册设备", value: data.equipment_count, hint: "启用中的设备种类", tone: "blue", glyph: "设" },
          { label: "待审批申请", value: data.pending_count, hint: "等待管理员处理", tone: "amber", glyph: "审" },
          { label: "已通过待借出", value: data.approved_count, hint: "已预留时间容量", tone: "cyan", glyph: "准" },
          { label: "借用中", value: data.borrowed_count, hint: "设备已实际交付", tone: "violet", glyph: "借" },
          { label: "超期未还", value: data.overdue_count, hint: "借用中且已过应还时间", tone: "red", glyph: "期" },
          { label: "低库存耗材", value: data.low_stock_count, hint: "库存不高于预警阈值", tone: "orange", glyph: "库" },
          { label: "耗材种类", value: data.consumable_count, hint: "启用中的耗材", tone: "green", glyph: "耗" },
          { label: "累计罚金", value: "¥" + money(data.total_fine), hint: "已归还记录的超期罚金", tone: "slate", glyph: "¥" },
        ]
      : [
          { label: "可借设备", value: data.equipment_count, hint: "当前启用的设备种类", tone: "blue", glyph: "设" },
          { label: "我的申请", value: data.my_request_count, hint: "全部申请记录", tone: "slate", glyph: "单" },
          { label: "待审批", value: data.my_pending_count, hint: "等待管理员处理", tone: "amber", glyph: "审" },
          { label: "已通过待借出", value: data.my_approved_count, hint: "请等待管理员办理借出", tone: "cyan", glyph: "准" },
          { label: "借用中", value: data.my_borrowed_count, hint: "尚未归还", tone: "violet", glyph: "借" },
          { label: "我的超期", value: data.my_overdue_count, hint: "借用中且已超期", tone: "red", glyph: "期" },
          { label: "低库存耗材", value: data.low_stock_count, hint: "库存不高于预警阈值", tone: "orange", glyph: "库" },
          { label: "我的累计罚金", value: "¥" + money(data.my_total_fine), hint: "以归还记录为准", tone: "green", glyph: "¥" },
        ];
    $("#stats-grid").innerHTML = cards.map(function (card) {
      return '<article class="stat-card tone-' + card.tone + '">' +
        '<div class="stat-top"><span>' + escapeHtml(card.label) + '</span><span class="stat-glyph" aria-hidden="true">' + card.glyph + "</span></div>" +
        '<strong class="stat-value">' + escapeHtml(card.value === undefined ? 0 : card.value) + "</strong>" +
        '<small>' + escapeHtml(card.hint) + "</small></article>";
    }).join("");
  }

  function recentRows(items) {
    return items.map(function (item) {
      const overdue = item.status === "borrowed" && new Date(item.end_at).getTime() < Date.now();
      return "<tr>" +
        '<td><span class="cell-title">' + escapeHtml(item.equipment_name || equipmentName(item.equipment_id)) + "</span>" +
        '<span class="cell-sub">申请 #' + item.id + " · " + formatShortDate(item.start_at) + " → " + formatShortDate(item.end_at) + "</span></td>" +
        (isAdmin ? "<td>" + escapeHtml(item.applicant_name || "用户 #" + item.user_id) + "</td>" : "") +
        "<td>" + item.quantity + " 台</td><td>" + statusBadge(item.status, overdue) + "</td></tr>";
    }).join("");
  }

  function renderRecentBorrows() {
    const container = $("#recent-borrows");
    if (!container) {
      return;
    }
    const items = state.borrows.slice(0, 5);
    if (!items.length) {
      container.innerHTML = emptyBlock("还没有借用记录", isAdmin ? "学生提交申请后会显示在这里。" : "前往“设备借用”选择一台设备开始申请。");
      return;
    }
    container.innerHTML = '<table class="data-table"><thead><tr><th>设备与时间</th>' +
      (isAdmin ? "<th>申请人</th>" : "") +
      "<th>数量</th><th>状态</th></tr></thead><tbody>" + recentRows(items) + "</tbody></table>";
  }

  async function loadDashboard() {
    try {
      state.dashboard = await api.get("/dashboard");
      renderDashboard();
    } catch (error) {
      toast(errorMessage(error), "error");
    }
  }

  /* ------------------------------ 设备台账 ------------------------------ */

  function renderEquipment() {
    const container = $("#equipment-list");
    const select = $("#equipment-category");
    const selected = select.value;
    const categories = Array.from(state.categories).sort(function (a, b) { return a.localeCompare(b, "zh-CN"); });
    select.innerHTML = '<option value="">全部类别</option>' + categories.map(function (item) {
      return '<option value="' + escapeHtml(item) + '">' + escapeHtml(item) + "</option>";
    }).join("");
    select.value = categories.includes(selected) ? selected : "";

    if (!state.equipment.length) {
      container.innerHTML = emptyBlock("没有符合条件的设备", isAdmin ? "可调整筛选条件，或点击右上角新增设备。" : "可调整筛选条件，等待管理员补充设备台账。");
      return;
    }
    const rows = state.equipment.map(function (item) {
      const active = item.is_active;
      const percent = item.total_quantity > 0 ? Math.round((item.available_quantity / item.total_quantity) * 100) : 0;
      const tone = item.available_quantity <= 0 ? "red" : (item.available_quantity <= item.total_quantity * 0.25 ? "amber" : "green");
      let actions = "";
      if (isAdmin) {
        actions = '<button type="button" class="btn btn-sm btn-secondary" data-action="edit-equipment" data-id="' + item.id + '">编辑</button>' +
          '<button type="button" class="btn btn-sm ' + (active ? "btn-danger-ghost" : "btn-success-ghost") + '" data-action="toggle-equipment" data-id="' + item.id + '">' + (active ? "停用" : "启用") + "</button>";
      } else {
        actions = active && item.available_quantity > 0
          ? '<button type="button" class="btn btn-sm btn-primary" data-action="borrow" data-id="' + item.id + '">申请借用</button>'
          : '<span class="muted">暂不可借</span>';
      }
      return '<tr class="' + (active ? "" : "row-muted") + '">' +
        '<td><span class="cell-title">' + escapeHtml(item.name) + '</span><span class="cell-sub">' + escapeHtml(item.asset_code) + (item.description ? " · " + escapeHtml(item.description) : "") + "</span></td>" +
        "<td>" + (item.category ? '<span class="tag">' + escapeHtml(item.category) + "</span>" : "—") + "</td>" +
        "<td>" + escapeHtml(item.location || "—") + "</td>" +
        '<td><div class="stock-line"><strong>' + item.available_quantity + "</strong><span>/ " + item.total_quantity + ' 台</span><div class="mini-track"><span class="fill-' + tone + '" style="width:' + percent + '%"></span></div></div></td>' +
        "<td>" + (active ? '<span class="badge badge-green">启用</span>' : '<span class="badge badge-gray">已停用</span>') + "</td>" +
        '<td><div class="row-actions">' + actions + "</div></td></tr>";
    }).join("");
    container.innerHTML = '<table class="data-table"><thead><tr><th>设备 / 资产编号</th><th>类别</th><th>存放位置</th><th>可用 / 总量</th><th>状态</th><th>操作</th></tr></thead><tbody>' + rows + "</tbody></table>";
  }

  async function loadEquipment() {
    try {
      const params = {
        q: $("#equipment-q").value.trim(),
        category: $("#equipment-category").value,
        only_available: $("#equipment-available").checked,
        include_inactive: isAdmin && $("#equipment-inactive").checked,
      };
      const rows = await api.get("/equipment", params);
      state.equipment = rows;
      rows.forEach(function (item) { if (item.category) { state.categories.add(item.category); } });
      renderEquipment();
    } catch (error) {
      $("#equipment-list").innerHTML = emptyBlock("设备加载失败", errorMessage(error));
      toast(errorMessage(error), "error");
    }
  }

  /* ------------------------------ 借用记录 ------------------------------ */

  function borrowNotes(item) {
    if (item.status === "returned") {
      const fine = Number(item.fine_amount || 0);
      return '<span class="cell-sub">归还 ' + formatDateTime(item.returned_at) + " · 超期 " + item.overdue_days + " 天 · 罚金 ¥" + money(fine) + "</span>";
    }
    if (item.status === "rejected") {
      return '<span class="cell-sub">驳回原因：' + escapeHtml(item.review_note || "—") + "</span>";
    }
    if (item.status === "borrowed") {
      return '<span class="cell-sub">' + (item.review_note ? "审批意见：" + escapeHtml(item.review_note) : "已办理借出，待归还") + "</span>";
    }
    if (item.status === "approved") {
      return '<span class="cell-sub">' + (item.review_note ? "审批意见：" + escapeHtml(item.review_note) : "审批已通过，等待办理借出") + "</span>";
    }
    return '<span class="cell-sub">' + (item.status === "cancelled" ? "申请人已取消，不再占用容量" : "提交后等待管理员审批") + "</span>";
  }

  function borrowActions(item) {
    const id = ' data-id="' + item.id + '"';
    if (isAdmin) {
      if (item.status === "pending") {
        return '<button type="button" class="btn btn-sm btn-success-ghost" data-action="approve-borrow"' + id + ">通过</button>" +
          '<button type="button" class="btn btn-sm btn-danger-ghost" data-action="reject-borrow"' + id + ">驳回</button>";
      }
      if (item.status === "approved") {
        return '<button type="button" class="btn btn-sm btn-primary" data-action="checkout-borrow"' + id + ">办理借出</button>";
      }
      if (item.status === "borrowed") {
        return '<button type="button" class="btn btn-sm btn-secondary" data-action="return-borrow"' + id + ">办理归还</button>";
      }
      return '<span class="muted">已办结</span>';
    }
    if (item.status === "pending") {
      return '<button type="button" class="btn btn-sm btn-danger-ghost" data-action="cancel-borrow"' + id + ">取消申请</button>";
    }
    if (item.status === "borrowed") {
      return '<button type="button" class="btn btn-sm btn-primary" data-action="return-borrow"' + id + ">归还设备</button>";
    }
    return '<span class="muted">—</span>';
  }

  function borrowRows(items) {
    return items.map(function (item) {
      const overdue = item.status === "borrowed" && new Date(item.end_at).getTime() < Date.now();
      return '<tr class="status-row-' + escapeHtml(item.status) + '">' +
        '<td><span class="cell-title">' + escapeHtml(item.equipment_name || equipmentName(item.equipment_id)) + '</span><span class="cell-sub">申请 #' + item.id + (isAdmin ? "" : " · 设备 #" + item.equipment_id) + "</span></td>" +
        (isAdmin ? "<td>" + escapeHtml(item.applicant_name || "用户 #" + item.user_id) + "</td>" : "") +
        "<td>" + item.quantity + " 台</td>" +
        '<td><span class="cell-title cell-date">' + formatDateTime(item.start_at) + '</span><span class="cell-sub">至 ' + formatDateTime(item.end_at) + "</span></td>" +
        '<td class="purpose-cell">' + escapeHtml(item.purpose || "未填写用途") + "</td>" +
        "<td>" + statusBadge(item.status, overdue) + "</td>" +
        "<td>" + borrowNotes(item) + "</td>" +
        '<td><div class="row-actions">' + borrowActions(item) + "</div></td></tr>";
    }).join("");
  }

  function renderBorrows() {
    const container = $("#borrow-list");
    if (!state.borrows.length) {
      container.innerHTML = emptyBlock("暂无借用记录", isAdmin ? "学生提交申请后将在这里进入审批流程。" : "在“设备借用”中选择可用设备提交第一条申请。");
      return;
    }
    container.innerHTML = '<table class="data-table borrow-table"><thead><tr><th>设备</th>' +
      (isAdmin ? "<th>申请人</th>" : "") +
      "<th>数量</th><th>借用时间段</th><th>用途</th><th>状态</th><th>审批 / 归还信息</th><th>操作</th></tr></thead><tbody>" +
      borrowRows(state.borrows) + "</tbody></table>";
  }

  async function loadBorrows() {
    try {
      state.borrows = await api.get("/borrows", { status: $("#borrow-status").value });
      renderBorrows();
      renderRecentBorrows();
    } catch (error) {
      $("#borrow-list").innerHTML = emptyBlock("借用记录加载失败", errorMessage(error));
      toast(errorMessage(error), "error");
    }
  }

  /* ------------------------------ 耗材库存 ------------------------------ */

  function renderConsumables() {
    const container = $("#consumable-list");
    if (!state.consumables.length) {
      container.innerHTML = emptyBlock("没有符合条件的耗材", isAdmin ? "可调整筛选条件，或点击右上角新增耗材。" : "可调整筛选条件后重试。");
      return;
    }
    container.innerHTML = state.consumables.map(function (item) {
      const low = item.is_active && item.current_stock <= item.warning_threshold;
      const percent = item.warning_threshold > 0
        ? Math.min(100, Math.round((item.current_stock / item.warning_threshold) * 100))
        : 100;
      let actions = "";
      if (isAdmin) {
        actions = '<button type="button" class="btn btn-sm btn-success-ghost" data-action="stock-in" data-id="' + item.id + '">入库</button>' +
          '<button type="button" class="btn btn-sm btn-amber-ghost" data-action="stock-out" data-id="' + item.id + '">出库</button>' +
          '<button type="button" class="btn btn-sm btn-secondary" data-action="edit-consumable" data-id="' + item.id + '">编辑</button>' +
          '<button type="button" class="btn btn-sm ' + (item.is_active ? "btn-danger-ghost" : "btn-success-ghost") + '" data-action="toggle-consumable" data-id="' + item.id + '">' + (item.is_active ? "停用" : "启用") + "</button>";
      }
      return '<article class="consumable-card ' + (low ? "is-low" : "") + (item.is_active ? "" : " is-inactive") + '">' +
        '<div class="consumable-head"><div><h4>' + escapeHtml(item.name) + '</h4><p>' + escapeHtml(item.location || "未设置存放位置") + "</p></div>" +
        (item.is_active ? (low ? '<span class="badge badge-red">低库存</span>' : '<span class="badge badge-green">库存正常</span>') : '<span class="badge badge-gray">已停用</span>') + "</div>" +
        '<div class="consumable-stock"><strong>' + item.current_stock + '</strong><span>' + escapeHtml(item.unit) + '</span><small>预警阈值 ' + item.warning_threshold + " " + escapeHtml(item.unit) + "</small></div>" +
        '<div class="stock-meter"><span class="' + (low ? "fill-red" : "fill-green") + '" style="width:' + percent + '%"></span></div>' +
        (isAdmin ? '<div class="card-actions">' + actions + "</div>" : "") + "</article>";
    }).join("");
  }

  async function loadConsumables() {
    try {
      state.consumables = await api.get("/consumables", {
        q: $("#consumable-q").value.trim(),
        low_stock: $("#consumable-low").checked,
        include_inactive: isAdmin && $("#consumable-inactive").checked,
      });
      renderConsumables();
    } catch (error) {
      $("#consumable-list").innerHTML = emptyBlock("耗材加载失败", errorMessage(error));
      toast(errorMessage(error), "error");
    }
  }

  /* ------------------------------ 库存流水与日志 ------------------------------ */

  async function loadTransactions() {
    if (!isAdmin) {
      return;
    }
    try {
      state.transactions = await api.get("/inventory/transactions", {
        transaction_type: $("#transaction-type").value,
        limit: 200,
      });
      renderTransactions();
    } catch (error) {
      $("#transaction-list").innerHTML = emptyBlock("库存流水加载失败", errorMessage(error));
      toast(errorMessage(error), "error");
    }
  }

  function renderTransactions() {
    const container = $("#transaction-list");
    if (!state.transactions.length) {
      container.innerHTML = emptyBlock("暂无库存流水", "耗材入库或出库后会自动生成记录。");
      return;
    }
    const rows = state.transactions.map(function (item) {
      const inbound = item.transaction_type === "IN";
      return "<tr><td>" + formatDateTime(item.created_at) + "</td>" +
        '<td><span class="cell-title">' + escapeHtml(item.consumable_name || "耗材 #" + item.consumable_id) + "</span></td>" +
        '<td><span class="badge badge-' + (inbound ? "green" : "amber") + '">' + (inbound ? "入库 IN" : "出库 OUT") + "</span></td>" +
        '<td class="' + (inbound ? "text-green" : "text-amber") + '"><strong>' + (inbound ? "+" : "−") + item.quantity + "</strong></td>" +
        '<td><span class="stock-transition">' + item.stock_before + ' <span>→</span> ' + item.stock_after + "</span></td>" +
        "<td>" + escapeHtml(item.operator_name || "用户 #" + item.operator_id) + "</td>" +
        '<td class="note-cell">' + escapeHtml(item.remark || "—") + "</td></tr>";
    }).join("");
    container.innerHTML = '<table class="data-table"><thead><tr><th>时间</th><th>耗材</th><th>类型</th><th>数量</th><th>变动前后</th><th>操作人</th><th>备注</th></tr></thead><tbody>' + rows + "</tbody></table>";
  }

  async function loadLogs() {
    if (!isAdmin) {
      return;
    }
    try {
      state.logs = await api.get("/logs", { action: $("#log-action").value.trim(), limit: 200 });
      renderLogs();
    } catch (error) {
      $("#log-list").innerHTML = emptyBlock("操作日志加载失败", errorMessage(error));
      toast(errorMessage(error), "error");
    }
  }

  function renderLogs() {
    const container = $("#log-list");
    if (!state.logs.length) {
      container.innerHTML = emptyBlock("没有符合条件的操作日志", "可清空筛选条件后重试。");
      return;
    }
    const rows = state.logs.map(function (item) {
      const label = ACTION_LABELS[item.action] || item.action;
      const target = item.target_type ? escapeHtml(item.target_type) + (item.target_id ? " #" + item.target_id : "") : "—";
      return "<tr><td>" + formatDateTime(item.created_at) + "</td>" +
        "<td>" + escapeHtml(item.operator_name || (item.user_id ? "用户 #" + item.user_id : "系统")) + "</td>" +
        '<td><span class="cell-title">' + escapeHtml(label) + '</span><span class="cell-sub">' + escapeHtml(item.action) + "</span></td>" +
        "<td>" + target + "</td>" +
        '<td class="note-cell">' + escapeHtml(item.detail || "—") + "</td></tr>";
    }).join("");
    container.innerHTML = '<table class="data-table"><thead><tr><th>时间</th><th>操作人</th><th>动作</th><th>对象</th><th>详情</th></tr></thead><tbody>' + rows + "</tbody></table>";
  }

  /* ------------------------------ 视图切换 ------------------------------ */

  function closeSidebar() {
    $("#sidebar").classList.remove("sidebar-open");
    $("#sidebar-backdrop").classList.remove("visible");
  }

  function showView(viewName) {
    if (!VIEW_META[viewName] || !$("#view-" + viewName)) {
      return;
    }
    state.view = viewName;
    $$(".view").forEach(function (section) { section.classList.toggle("active", section.id === "view-" + viewName); });
    $$(".nav-item").forEach(function (button) { button.classList.toggle("active", button.dataset.view === viewName); });
    $("#view-title").textContent = VIEW_META[viewName].title;
    $("#view-eyebrow").textContent = VIEW_META[viewName].eyebrow;
    closeSidebar();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  /* ------------------------------ 通用弹窗 ------------------------------ */

  const dialog = $("#app-dialog");
  const dialogForm = $("#dialog-form");
  const dialogBody = $("#dialog-body");
  const dialogSubmit = $("#dialog-submit");
  let dialogHandler = null;

  function fieldHtml(field) {
    const id = "dialog-field-" + field.name;
    const requiredMark = field.required ? ' <em aria-hidden="true">*</em>' : "";
    const hint = field.hint ? '<small class="field-hint">' + escapeHtml(field.hint) + "</small>" : "";
    const attributes = ' id="' + id + '" name="' + escapeHtml(field.name) + '"' +
      ' data-value-type="' + escapeHtml(field.type || "text") + '"' +
      (field.required ? " required" : "") +
      (field.min !== undefined ? ' min="' + escapeHtml(field.min) + '"' : "") +
      (field.max !== undefined ? ' max="' + escapeHtml(field.max) + '"' : "") +
      (field.step !== undefined ? ' step="' + escapeHtml(field.step) + '"' : "") +
      (field.placeholder ? ' placeholder="' + escapeHtml(field.placeholder) + '"' : "") +
      (field.maxlength ? ' maxlength="' + escapeHtml(field.maxlength) + '"' : "");
    let control;
    if (field.type === "textarea") {
      control = "<textarea" + attributes + " rows=\"3\">" + escapeHtml(field.value || "") + "</textarea>";
    } else {
      control = '<input type="' + escapeHtml(field.type || "text") + '"' + attributes + ' value="' + escapeHtml(field.value === undefined || field.value === null ? "" : field.value) + '">';
    }
    return '<label class="field" for="' + id + '"><span>' + escapeHtml(field.label) + requiredMark + "</span>" + control + hint + "</label>";
  }

  function openDialog(config) {
    $("#dialog-title").textContent = config.title;
    dialogBody.innerHTML = (config.description ? '<p class="dialog-desc">' + escapeHtml(config.description) + "</p>" : "") +
      (config.fields || []).map(fieldHtml).join("");
    dialogSubmit.textContent = config.submitLabel || "确认";
    dialogSubmit.className = "btn " + (config.tone === "danger" ? "btn-danger" : config.tone === "success" ? "btn-success" : "btn-primary");
    dialogSubmit.disabled = false;
    dialogHandler = config.onSubmit || null;
    if (!dialog.open) {
      dialog.showModal();
    }
    const first = dialog.querySelector("input:not([type=hidden]), textarea, select");
    if (first) {
      window.setTimeout(function () { first.focus(); }, 30);
    }
  }

  function closeDialog() {
    if (dialog.open) {
      dialog.close();
    }
  }

  $("#dialog-close").addEventListener("click", closeDialog);
  $("#dialog-cancel").addEventListener("click", closeDialog);
  dialog.addEventListener("click", function (event) {
    if (event.target === dialog) {
      closeDialog();
    }
  });
  dialog.addEventListener("close", function () {
    dialogHandler = null;
    dialogForm.reset();
  });

  dialogForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    if (!dialogHandler) {
      return;
    }
    const values = {};
    let invalid = null;
    $$("[data-value-type]", dialogBody).forEach(function (control) {
      const raw = control.value.trim();
      if (control.required && !raw) {
        invalid = control;
      }
      values[control.name] = control.dataset.valueType === "number" ? Number(raw) : raw;
    });
    if (invalid) {
      toast("请填写必填项后再提交。", "error");
      invalid.focus();
      return;
    }
    dialogSubmit.disabled = true;
    const originalText = dialogSubmit.textContent;
    dialogSubmit.textContent = "正在处理…";
    try {
      await dialogHandler(values);
      closeDialog();
    } catch (error) {
      toast(errorMessage(error), "error");
    } finally {
      dialogSubmit.disabled = false;
      dialogSubmit.textContent = originalText;
    }
  });

  /* ------------------------------ 业务操作 ------------------------------ */

  function openEquipmentDialog(item) {
    openDialog({
      title: item ? "编辑设备资料" : "新增设备",
      description: item ? "修改设备资料或总数量。总数量不能低于当前实际借出的数量。" : "新增设备后，初始可用数量等于总数量。",
      submitLabel: item ? "保存修改" : "新增设备",
      fields: [
        { name: "name", label: "设备名称", value: item ? item.name : "", required: true, maxlength: 100, placeholder: "例如：数字示波器" },
        { name: "asset_code", label: "资产编号", value: item ? item.asset_code : "", required: true, maxlength: 60, placeholder: "例如：LAB-EQ-004" },
        { name: "category", label: "设备类别", value: item ? item.category || "" : "", maxlength: 60, placeholder: "例如：测量仪器" },
        { name: "location", label: "存放位置", value: item ? item.location || "" : "", maxlength: 100, placeholder: "例如：A楼 201" },
        { name: "total_quantity", label: "设备总数量", type: "number", min: 1, step: 1, value: item ? item.total_quantity : 1, required: true },
        { name: "description", label: "设备说明", type: "textarea", value: item ? item.description || "" : "", maxlength: 500, placeholder: "选填，简要描述设备用途或型号" },
      ],
      onSubmit: async function (values) {
        values.total_quantity = Number(values.total_quantity);
        if (item) {
          await api.patch("/equipment/" + item.id, values);
          toast("设备资料已更新。");
        } else {
          await api.post("/equipment", values);
          toast("设备已加入台账。");
        }
        await Promise.all([loadEquipment(), loadDashboard()]);
      },
    });
  }

  function openBorrowDialog(item) {
    const start = new Date();
    start.setMinutes(0, 0, 0);
    start.setHours(start.getHours() + 1);
    const end = new Date(start.getTime() + 2 * 60 * 60 * 1000);
    openDialog({
      title: "申请借用 · " + item.name,
      description: "资产编号 " + item.asset_code + "，当前可借 " + item.available_quantity + " / " + item.total_quantity + " 台。重叠时间段内的有效申请会累计占用容量。",
      submitLabel: "提交申请",
      fields: [
        { name: "quantity", label: "借用数量", type: "number", min: 1, max: item.available_quantity, step: 1, value: 1, required: true },
        { name: "start_at", label: "借用开始时间", type: "datetime-local", value: localInputValue(start), required: true },
        { name: "end_at", label: "计划归还时间", type: "datetime-local", value: localInputValue(end), required: true },
        { name: "purpose", label: "借用用途", type: "textarea", value: "", maxlength: 200, placeholder: "例如：课程实验数据采集（选填）" },
      ],
      onSubmit: async function (values) {
        if (new Date(values.end_at).getTime() <= new Date(values.start_at).getTime()) {
          throw new Error("计划归还时间必须晚于借用开始时间。");
        }
        await api.post("/borrows", {
          equipment_id: item.id,
          quantity: Number(values.quantity),
          start_at: values.start_at,
          end_at: values.end_at,
          purpose: values.purpose,
        });
        toast("借用申请已提交，等待管理员审批。");
        await Promise.all([loadBorrows(), loadDashboard()]);
        showView("borrows");
      },
    });
  }

  function openApproveDialog(item) {
    openDialog({
      title: "审批通过 · 申请 #" + item.id,
      description: "设备：" + (item.equipment_name || equipmentName(item.equipment_id)) + "；数量：" + item.quantity + " 台。系统会排除本申请自身后重新校验时间容量。",
      submitLabel: "确认通过",
      tone: "success",
      fields: [{ name: "note", label: "审批意见", value: "同意借用", maxlength: 500, placeholder: "选填审批意见" }],
      onSubmit: async function (values) {
        await api.post("/borrows/" + item.id + "/approve", { note: values.note });
        toast("已审批通过，接下来请为学生办理借出。");
        await Promise.all([loadBorrows(), loadDashboard()]);
      },
    });
  }

  function openRejectDialog(item) {
    openDialog({
      title: "驳回申请 · 申请 #" + item.id,
      description: "请填写明确的驳回原因，学生可在借用记录中看到该说明。",
      submitLabel: "确认驳回",
      tone: "danger",
      fields: [{ name: "reason", label: "驳回原因", type: "textarea", required: true, maxlength: 500, placeholder: "例如：该时间段设备维护，请改约其他时间" }],
      onSubmit: async function (values) {
        await api.post("/borrows/" + item.id + "/reject", { reason: values.reason });
        toast("申请已驳回。");
        await Promise.all([loadBorrows(), loadDashboard()]);
      },
    });
  }

  function confirmCheckout(item) {
    openDialog({
      title: "办理借出 · 申请 #" + item.id,
      description: "确认已把 " + item.quantity + " 台“" + (item.equipment_name || equipmentName(item.equipment_id)) + "”交给申请人？办理后设备可用数量会扣减，状态变为“借用中”。",
      submitLabel: "确认办理借出",
      onSubmit: async function () {
        await api.post("/borrows/" + item.id + "/checkout");
        toast("借出成功，设备可用数量已扣减。");
        await Promise.all([loadBorrows(), loadEquipment(), loadDashboard()]);
      },
    });
  }

  function confirmReturn(item) {
    openDialog({
      title: "归还设备 · 申请 #" + item.id,
      description: "确认归还 " + item.quantity + " 台“" + (item.equipment_name || equipmentName(item.equipment_id)) + "”？系统将按自然日计算超期天数与每天 ¥5.00 的罚金，并恢复设备可用数量。",
      submitLabel: "确认归还",
      onSubmit: async function () {
        const result = await api.post("/borrows/" + item.id + "/return");
        toast("归还成功：超期 " + result.overdue_days + " 天，罚金 ¥" + money(result.fine_amount) + "。");
        await Promise.all([loadBorrows(), loadEquipment(), loadDashboard()]);
      },
    });
  }

  function confirmCancel(item) {
    openDialog({
      title: "取消申请 · 申请 #" + item.id,
      description: "取消后该申请不再占用设备时间容量，且不能恢复。确认取消这条待审批申请？",
      submitLabel: "确认取消",
      tone: "danger",
      onSubmit: async function () {
        await api.post("/borrows/" + item.id + "/cancel");
        toast("申请已取消，占用的时间容量已释放。");
        await Promise.all([loadBorrows(), loadDashboard()]);
      },
    });
  }

  function openStockDialog(item, kind) {
    const inbound = kind === "in";
    openDialog({
      title: (inbound ? "耗材入库" : "耗材出库") + " · " + item.name,
      description: "当前库存 " + item.current_stock + " " + item.unit + "，预警阈值 " + item.warning_threshold + " " + item.unit + "。变动会自动生成库存流水与操作日志。",
      submitLabel: inbound ? "确认入库" : "确认出库",
      tone: inbound ? "success" : "primary",
      fields: [
        { name: "quantity", label: "变动数量（" + item.unit + "）", type: "number", min: 1, max: inbound ? undefined : item.current_stock, step: 1, value: 1, required: true },
        { name: "remark", label: "备注", value: inbound ? "采购入库" : "教学领用", maxlength: 200, placeholder: "选填，例如：采购入库、课程实验领用" },
      ],
      onSubmit: async function (values) {
        const quantity = Number(values.quantity);
        if (!inbound && quantity > item.current_stock) {
          throw new Error("出库数量不能超过当前库存 " + item.current_stock + " " + item.unit + "。");
        }
        await api.post("/consumables/" + item.id + "/" + kind, { quantity: quantity, remark: values.remark });
        toast((inbound ? "入库" : "出库") + "成功，库存已更新为 " + (inbound ? item.current_stock + quantity : item.current_stock - quantity) + " " + item.unit + "。");
        await Promise.all([loadConsumables(), loadDashboard(), loadTransactions()]);
      },
    });
  }

  function openConsumableDialog(item) {
    const fields = [
      { name: "name", label: "耗材名称", value: item ? item.name : "", required: true, maxlength: 100, placeholder: "例如：无尘擦拭纸" },
      { name: "unit", label: "计量单位", value: item ? item.unit : "", required: true, maxlength: 20, placeholder: "例如：包、盒、瓶" },
    ];
    if (!item) {
      fields.push({ name: "current_stock", label: "初始库存", type: "number", min: 0, step: 1, value: 0, required: true, hint: "初始库存大于 0 时会自动生成一条入库流水。" });
    }
    fields.push(
      { name: "warning_threshold", label: "库存预警阈值", type: "number", min: 0, step: 1, value: item ? item.warning_threshold : 5, required: true, hint: "库存小于或等于该值时显示为低库存。" },
      { name: "location", label: "存放位置", value: item ? item.location || "" : "", maxlength: 100, placeholder: "例如：耗材柜 A1" }
    );
    openDialog({
      title: item ? "编辑耗材资料" : "新增耗材",
      description: item ? "库存数量不能在这里直接修改，请使用“入库”或“出库”并留下流水。" : "新增耗材并设置初始库存、计量单位与预警阈值。",
      submitLabel: item ? "保存修改" : "新增耗材",
      fields: fields,
      onSubmit: async function (values) {
        values.warning_threshold = Number(values.warning_threshold);
        if (item) {
          await api.patch("/consumables/" + item.id, values);
          toast("耗材资料已更新。");
        } else {
          values.current_stock = Number(values.current_stock);
          await api.post("/consumables", values);
          toast("耗材已加入库存台账。");
        }
        await Promise.all([loadConsumables(), loadDashboard(), loadTransactions()]);
      },
    });
  }

  function confirmToggleEquipment(item) {
    const active = item.is_active;
    openDialog({
      title: (active ? "停用设备" : "启用设备") + " · " + item.name,
      description: active ? "停用后学生将无法申请该设备，历史记录仍保留。存在待审批、已预留或借出中记录时系统会拒绝停用。" : "启用后设备会重新出现在学生的可借设备目录中。",
      submitLabel: active ? "确认停用" : "确认启用",
      tone: active ? "danger" : "success",
      onSubmit: async function () {
        await api.patch("/equipment/" + item.id, { is_active: !active });
        toast(active ? "设备已停用。" : "设备已重新启用。");
        await Promise.all([loadEquipment(), loadDashboard()]);
      },
    });
  }

  function confirmToggleConsumable(item) {
    const active = item.is_active;
    openDialog({
      title: (active ? "停用耗材" : "启用耗材") + " · " + item.name,
      description: active ? "停用后该耗材不再出现在默认库存列表，也不能继续出入库；历史流水仍可查询。" : "启用后该耗材会重新出现在库存列表，并可继续办理出入库。",
      submitLabel: active ? "确认停用" : "确认启用",
      tone: active ? "danger" : "success",
      onSubmit: async function () {
        await api.patch("/consumables/" + item.id, { is_active: !active });
        toast(active ? "耗材已停用。" : "耗材已重新启用。");
        await Promise.all([loadConsumables(), loadDashboard()]);
      },
    });
  }

  /* ------------------------------ 事件绑定与启动 ------------------------------ */

  document.addEventListener("click", function (event) {
    const navigation = event.target.closest("[data-view], [data-goto]");
    if (navigation) {
      event.preventDefault();
      showView(navigation.dataset.view || navigation.dataset.goto);
      return;
    }
    const button = event.target.closest("[data-action]");
    if (!button) {
      return;
    }
    const id = Number(button.dataset.id || 0);
    const action = button.dataset.action;
    if (action === "add-equipment") {
      openEquipmentDialog(null);
    } else if (action === "edit-equipment") {
      const item = state.equipment.find(function (entry) { return entry.id === id; });
      if (item) { openEquipmentDialog(item); }
    } else if (action === "toggle-equipment") {
      const item = state.equipment.find(function (entry) { return entry.id === id; });
      if (item) { confirmToggleEquipment(item); }
    } else if (action === "borrow") {
      const item = state.equipment.find(function (entry) { return entry.id === id; });
      if (item) { openBorrowDialog(item); }
    } else if (action === "approve-borrow") {
      const item = state.borrows.find(function (entry) { return entry.id === id; });
      if (item) { openApproveDialog(item); }
    } else if (action === "reject-borrow") {
      const item = state.borrows.find(function (entry) { return entry.id === id; });
      if (item) { openRejectDialog(item); }
    } else if (action === "checkout-borrow") {
      const item = state.borrows.find(function (entry) { return entry.id === id; });
      if (item) { confirmCheckout(item); }
    } else if (action === "return-borrow") {
      const item = state.borrows.find(function (entry) { return entry.id === id; });
      if (item) { confirmReturn(item); }
    } else if (action === "cancel-borrow") {
      const item = state.borrows.find(function (entry) { return entry.id === id; });
      if (item) { confirmCancel(item); }
    } else if (action === "add-consumable") {
      openConsumableDialog(null);
    } else if (action === "edit-consumable") {
      const item = state.consumables.find(function (entry) { return entry.id === id; });
      if (item) { openConsumableDialog(item); }
    } else if (action === "toggle-consumable") {
      const item = state.consumables.find(function (entry) { return entry.id === id; });
      if (item) { confirmToggleConsumable(item); }
    } else if (action === "stock-in" || action === "stock-out") {
      const item = state.consumables.find(function (entry) { return entry.id === id; });
      if (item) { openStockDialog(item, action === "stock-in" ? "in" : "out"); }
    } else if (action === "reset-equipment") {
      $("#equipment-filters").reset();
      loadEquipment();
    } else if (action === "reset-consumables") {
      $("#consumable-filters").reset();
      loadConsumables();
    } else if (action === "reset-logs") {
      $("#log-filters").reset();
      loadLogs();
    }
  });

  $("#equipment-filters").addEventListener("submit", function (event) {
    event.preventDefault();
    loadEquipment();
  });
  $("#consumable-filters").addEventListener("submit", function (event) {
    event.preventDefault();
    loadConsumables();
  });
  $("#borrow-status").addEventListener("change", loadBorrows);
  if (isAdmin) {
    $("#transaction-type").addEventListener("change", loadTransactions);
    $("#log-filters").addEventListener("submit", function (event) {
      event.preventDefault();
      loadLogs();
    });
  }

  $("#logout-btn").addEventListener("click", async function () {
    const button = $("#logout-btn");
    button.disabled = true;
    try {
      await api.post("/auth/logout");
      window.location.href = "/login";
    } catch (error) {
      toast(errorMessage(error), "error");
      button.disabled = false;
    }
  });
  $("#menu-btn").addEventListener("click", function () {
    $("#sidebar").classList.add("sidebar-open");
    $("#sidebar-backdrop").classList.add("visible");
  });
  $("#sidebar-backdrop").addEventListener("click", closeSidebar);

  async function initialize() {
    $("#today-label").textContent = new Intl.DateTimeFormat("zh-CN", {
      year: "numeric", month: "long", day: "numeric", weekday: "short",
    }).format(new Date());
    const tasks = [loadDashboard(), loadEquipment(), loadBorrows(), loadConsumables()];
    if (isAdmin) {
      tasks.push(loadTransactions(), loadLogs());
    }
    await Promise.allSettled(tasks);
    showView("overview");
  }

  initialize();
})();
