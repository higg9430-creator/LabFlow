/** 登录与注册页面交互。 */
(function () {
  "use strict";

  const form = document.querySelector("[data-auth-form]");
  if (!form) {
    return;
  }
  const api = window.LabFlowAPI;
  const mode = form.dataset.authForm;
  const message = document.getElementById("auth-message");
  const submitButton = document.getElementById("auth-submit");

  function showMessage(text, type) {
    message.textContent = text || "";
    message.className = "form-message" + (text ? " " + (type || "error") : "");
  }

  function setBusy(busy) {
    submitButton.disabled = busy;
    submitButton.textContent = busy ? (mode === "login" ? "正在登录…" : "正在注册…") : (mode === "login" ? "登 录" : "注 册");
  }

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    showMessage("");
    const data = Object.fromEntries(new FormData(form).entries());
    const username = String(data.username || "").trim();
    const password = String(data.password || "");
    if (!username || !password) {
      showMessage("请填写用户名和密码。");
      return;
    }
    if (mode === "register") {
      const fullName = String(data.full_name || "").trim();
      if (username.length < 3 || /\s/.test(username)) {
        showMessage("用户名至少 3 个字符，且不能包含空格。");
        return;
      }
      if (!fullName) {
        showMessage("请填写姓名或显示名。");
        return;
      }
      if (password.length < 8) {
        showMessage("密码至少需要 8 位。");
        return;
      }
      if (password !== data.confirm_password) {
        showMessage("两次输入的密码不一致。");
        return;
      }
    }
    setBusy(true);
    try {
      if (mode === "login") {
        await api.post("/auth/login", { username: username, password: password });
        window.location.href = "/";
      } else {
        await api.post("/auth/register", {
          username: username,
          full_name: String(data.full_name || "").trim(),
          password: password,
        });
        window.sessionStorage.setItem("labflow_flash", "注册成功，请使用新账号登录。");
        window.location.href = "/login";
      }
    } catch (error) {
      showMessage(error.message || "操作失败，请稍后重试。");
    } finally {
      setBusy(false);
    }
  });

  document.querySelectorAll("[data-demo-username]").forEach(function (button) {
    button.addEventListener("click", function () {
      const username = document.getElementById(mode === "login" ? "login-username" : "register-username");
      const password = document.getElementById(mode === "login" ? "login-password" : "register-password");
      if (username) {
        username.value = button.dataset.demoUsername || "";
      }
      if (password) {
        password.value = button.dataset.demoPassword || "";
      }
      showMessage("已填入演示账号，点击登录即可进入。", "success");
      if (password) {
        password.focus();
      }
    });
  });

  const flash = window.sessionStorage.getItem("labflow_flash");
  if (flash && mode === "login") {
    window.sessionStorage.removeItem("labflow_flash");
    showMessage(flash, "success");
  }
})();
