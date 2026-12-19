/**
 * LabFlow 前端 API 客户端。
 * 统一处理 JSON 编解码、FastAPI 错误结构和会话失效跳转。
 */
(function () {
  "use strict";

  class ApiError extends Error {
    constructor(message, status, code) {
      super(message);
      this.name = "ApiError";
      this.status = status || 0;
      this.code = code || "request_failed";
    }
  }

  function validationMessage(detail) {
    if (!Array.isArray(detail)) {
      return typeof detail === "string" ? detail : "";
    }
    return detail
      .map(function (item) {
        const location = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : "";
        return (location ? location + "：" : "") + (item.msg || "输入不合法");
      })
      .join("；");
  }

  async function request(path, options) {
    const config = options || {};
    const method = config.method || "GET";
    const headers = { Accept: "application/json" };
    const init = { method: method, headers: headers, credentials: "same-origin" };
    if (config.body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(config.body);
    }

    let response;
    try {
      response = await fetch("/api" + path, init);
    } catch (networkError) {
      throw new ApiError("无法连接服务器，请确认后端服务已启动。", 0, "network_error");
    }

    let payload = null;
    const text = await response.text();
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch (parseError) {
        payload = null;
      }
    }

    if (!response.ok) {
      const isCredentialCall = path.indexOf("/auth/login") === 0 || path.indexOf("/auth/register") === 0;
      if (response.status === 401 && !isCredentialCall) {
        window.location.replace("/login");
      }
      const message =
        validationMessage(payload && payload.detail) ||
        (payload && payload.message) ||
        "请求失败（HTTP " + response.status + "）";
      throw new ApiError(message, response.status, payload && payload.code);
    }
    return payload;
  }

  function queryString(params) {
    const search = new URLSearchParams();
    Object.keys(params || {}).forEach(function (key) {
      const value = params[key];
      if (value !== undefined && value !== null && value !== "" && value !== false) {
        search.set(key, String(value));
      }
    });
    const text = search.toString();
    return text ? "?" + text : "";
  }

  window.LabFlowAPI = {
    ApiError: ApiError,
    request: request,
    queryString: queryString,
    get: function (path, params) {
      return request(path + queryString(params), { method: "GET" });
    },
    post: function (path, body) {
      return request(path, { method: "POST", body: body === undefined ? {} : body });
    },
    patch: function (path, body) {
      return request(path, { method: "PATCH", body: body });
    },
    del: function (path) {
      return request(path, { method: "DELETE" });
    },
  };
})();
