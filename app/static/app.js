(() => {
  "use strict";

  const API_BASE = "/api/v1";
  const STORAGE_TOKEN_KEY = "comic_panel_access_token";
  const STORAGE_USER_KEY = "comic_panel_user";
  const EDITORIAL_TYPES = new Set(["Manga", "Cómic"]);

  const state = {
    token: localStorage.getItem(STORAGE_TOKEN_KEY) || null,
    user: loadStoredUser(),
    page: 1,
    limit: 10,
    totalPages: 1,
    editingProductId: null,
    catalogs: {
      publishers: [],
      franchises: [],
      demographics: [],
    },
    productsLookup: new Map(),
  };

  function loadStoredUser() {
    try {
      const raw = localStorage.getItem(STORAGE_USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function saveSession(token, user) {
    state.token = token;
    state.user = user;
    if (token) {
      localStorage.setItem(STORAGE_TOKEN_KEY, token);
    } else {
      localStorage.removeItem(STORAGE_TOKEN_KEY);
    }
    if (user) {
      localStorage.setItem(STORAGE_USER_KEY, JSON.stringify(user));
    } else {
      localStorage.removeItem(STORAGE_USER_KEY);
    }
    renderAuthBar();
    renderReportsAuthState();
  }

  function clearSession() {
    saveSession(null, null);
  }

  function isStaffUser() {
    const role = String(state.user?.rol || "").toLowerCase();
    return Boolean(state.token && (role === "admin" || role === "empleado"));
  }

  // Utilidad segura para construir nodos sin innerHTML (protección XSS)
  function createEl(tag, options = {}, children = []) {
    const node = document.createElement(tag);
    if (options.className) node.className = options.className;
    if (options.text !== undefined && options.text !== null) {
      node.textContent = String(options.text);
    }
    if (options.attrs) {
      for (const [key, val] of Object.entries(options.attrs)) {
        if (val !== undefined && val !== null) {
          node.setAttribute(key, String(val));
        }
      }
    }
    if (options.onClick) {
      node.addEventListener("click", options.onClick);
    }
    for (const child of children) {
      if (child !== null && child !== undefined) {
        node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
      }
    }
    return node;
  }

  function showToast(message, type = "info") {
    const container = document.getElementById("toast-container");
    const toast = createEl("div", { className: `toast toast-${type}` }, [
      createEl("span", { text: message }),
      createEl("button", {
        className: "toast-close",
        text: "×",
        attrs: { type: "button", "aria-label": "Cerrar notificación" },
        onClick: () => toast.remove(),
      }),
    ]);
    container.appendChild(toast);
    setTimeout(() => {
      if (toast.isConnected) toast.remove();
    }, 5000);
  }

  function formatApiError(payload, status) {
    if (!payload) return `Error HTTP ${status}`;
    if (typeof payload.detail === "string") return payload.detail;
    if (Array.isArray(payload.detail)) {
      return payload.detail
        .map((item) => {
          const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : "";
          return field ? `${field}: ${item.msg}` : item.msg;
        })
        .join(" | ");
    }
    return `Error HTTP ${status}`;
  }

  async function apiFetch(path, options = {}) {
    const headers = new Headers(options.headers || {});
    if (state.token) {
      headers.set("Authorization", `Bearer ${state.token}`);
    }
    if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }

    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });

    if (response.status === 204) {
      return null;
    }

    let data = null;
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      data = await response.json();
    } else {
      const txt = await response.text();
      data = txt ? { detail: txt } : null;
    }

    if (!response.ok) {
      const error = new Error(formatApiError(data, response.status));
      error.status = response.status;
      throw error;
    }

    return data;
  }

  // ---------- Autenticación ----------
  function getRoleBadgeClass(role) {
    const normalized = String(role || "").toLowerCase();
    if (normalized === "admin") return "badge badge-admin";
    if (normalized === "empleado") return "badge badge-empleado";
    return "badge badge-cliente";
  }

  function renderAuthBar() {
    const loggedInEl = document.getElementById("auth-logged-in");
    const loggedOutEl = document.getElementById("auth-logged-out");
    const emailEl = document.getElementById("user-email");
    const roleEl = document.getElementById("user-role");

    if (state.token && state.user) {
      loggedInEl.classList.remove("hidden");
      loggedOutEl.classList.add("hidden");
      emailEl.textContent = state.user.email || "";
      roleEl.textContent = state.user.rol || "";
      roleEl.className = getRoleBadgeClass(state.user.rol);
    } else {
      loggedInEl.classList.add("hidden");
      loggedOutEl.classList.remove("hidden");
    }
  }

  function setupAuthUI() {
    const tabLogin = document.getElementById("auth-tab-login");
    const tabRegister = document.getElementById("auth-tab-register");
    const loginForm = document.getElementById("login-form");
    const registerForm = document.getElementById("register-form");

    function switchAuthMode(mode) {
      const isLogin = mode === "login";
      tabLogin.classList.toggle("active", isLogin);
      tabRegister.classList.toggle("active", !isLogin);
      loginForm.classList.toggle("hidden", !isLogin);
      registerForm.classList.toggle("hidden", isLogin);
    }

    tabLogin.addEventListener("click", () => switchAuthMode("login"));
    tabRegister.addEventListener("click", () => switchAuthMode("register"));

    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const email = document.getElementById("login-email").value.trim();
      const password = document.getElementById("login-password").value;
      try {
        const res = await apiFetch("/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        saveSession(res.access_token, res.user);
        loginForm.reset();
        showToast(`Sesión iniciada como ${res.user.email} (${res.user.rol}).`, "success");
        if (isStaffUser()) {
          await loadReportsData({ silent: true });
        }
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    registerForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const email = document.getElementById("register-email").value.trim();
      const password = document.getElementById("register-password").value;
      try {
        const user = await apiFetch("/users/register", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        registerForm.reset();
        document.getElementById("login-email").value = user.email;
        switchAuthMode("login");
        showToast(`Cliente registrado (${user.email}). Ahora podés iniciar sesión.`, "success");
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    document.getElementById("btn-logout").addEventListener("click", () => {
      clearSession();
      showToast("Sesión cerrada.", "info");
    });
  }

  async function validateSessionOnLoad() {
    renderAuthBar();
    renderReportsAuthState();
    if (!state.token) return;
    try {
      const me = await apiFetch("/auth/me");
      saveSession(state.token, me);
    } catch (err) {
      clearSession();
      showToast(`Sesión expirada o inválida: ${err.message}`, "info");
    }
  }

  // ---------- Navegación por Tabs ----------
  function switchTab(target) {
    const buttons = document.querySelectorAll(".tab-btn");
    const panels = document.querySelectorAll(".tab-panel");

    buttons.forEach((b) => {
      const active = b.dataset.tab === target;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    panels.forEach((p) => {
      p.classList.toggle("hidden", p.id !== `tab-${target}`);
      p.classList.toggle("active", p.id === `tab-${target}`);
    });
  }

  function setupTabs() {
    const buttons = document.querySelectorAll(".tab-btn");

    buttons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.tab;
        switchTab(target);

        if (target === "stock") {
          loadStockData();
        } else if (target === "reportes" && isStaffUser()) {
          loadReportsData();
        }
      });
    });
  }

  // ---------- Catálogos ----------
  const CATALOG_CONFIG = {
    publishers: {
      endpoint: "/publishers/",
      listId: "list-publishers",
      countId: "count-publishers",
      singular: "editorial",
    },
    franchises: {
      endpoint: "/franchises/",
      listId: "list-franchises",
      countId: "count-franchises",
      singular: "franquicia",
    },
    demographics: {
      endpoint: "/demographics/",
      listId: "list-demographics",
      countId: "count-demographics",
      singular: "demografía",
    },
  };

  function populateSelect(selectEl, items, placeholder, preserveValue = true) {
    const prev = preserveValue ? selectEl.value : "";
    selectEl.replaceChildren();
    if (placeholder !== null) {
      selectEl.appendChild(createEl("option", { text: placeholder, attrs: { value: "" } }));
    }
    items.forEach((item) => {
      selectEl.appendChild(
        createEl("option", { text: item.nombre, attrs: { value: item.id } })
      );
    });
    if (preserveValue && prev && [...selectEl.options].some((o) => o.value === prev)) {
      selectEl.value = prev;
    }
  }

  function renderCatalogCard(key) {
    const cfg = CATALOG_CONFIG[key];
    const listEl = document.getElementById(cfg.listId);
    const countEl = document.getElementById(cfg.countId);
    const items = state.catalogs[key];

    countEl.textContent = String(items.length);
    listEl.replaceChildren();

    if (items.length === 0) {
      listEl.appendChild(
        createEl("li", { className: "catalog-item muted-text", text: "Sin registros todavía." })
      );
      return;
    }

    items.forEach((item) => {
      const li = createEl("li", { className: "catalog-item" }, [
        createEl("div", { className: "catalog-item-name" }, [
          createEl("span", { className: "catalog-id mono", text: `#${item.id}` }),
          createEl("span", { text: item.nombre }),
        ]),
        createEl("button", {
          className: "btn btn-danger btn-xs",
          text: "Eliminar",
          attrs: { type: "button" },
          onClick: () => deleteCatalogItem(key, item),
        }),
      ]);
      listEl.appendChild(li);
    });
  }

  function refreshCatalogSelects() {
    populateSelect(
      document.getElementById("prod-franquicia"),
      state.catalogs.franchises,
      "Seleccionar franquicia..."
    );
    populateSelect(
      document.getElementById("prod-editorial"),
      state.catalogs.publishers,
      "Seleccionar editorial..."
    );
    populateSelect(
      document.getElementById("prod-demografia"),
      state.catalogs.demographics,
      "Sin demografía (opcional)"
    );
    populateSelect(
      document.getElementById("filter-editorial"),
      state.catalogs.publishers,
      "Todas las editoriales"
    );
    populateSelect(
      document.getElementById("filter-franquicia"),
      state.catalogs.franchises,
      "Todas las franquicias"
    );
  }

  async function loadCatalogs() {
    try {
      const [publishers, franchises, demographics] = await Promise.all([
        apiFetch("/publishers/?limit=100"),
        apiFetch("/franchises/?limit=100"),
        apiFetch("/demographics/?limit=100"),
      ]);
      state.catalogs.publishers = publishers;
      state.catalogs.franchises = franchises;
      state.catalogs.demographics = demographics;

      renderCatalogCard("publishers");
      renderCatalogCard("franchises");
      renderCatalogCard("demographics");
      refreshCatalogSelects();
    } catch (err) {
      showToast(`Error cargando catálogos: ${err.message}`, "error");
    }
  }

  async function deleteCatalogItem(key, item) {
    const cfg = CATALOG_CONFIG[key];
    if (!confirm(`¿Eliminar ${cfg.singular} "${item.nombre}"?`)) return;
    try {
      await apiFetch(`${cfg.endpoint}${item.id}`, { method: "DELETE" });
      showToast(`Se eliminó ${cfg.singular} "${item.nombre}".`, "success");
      await loadCatalogs();
      await loadProducts();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function setupCatalogForms() {
    document.querySelectorAll(".inline-add-form").forEach((form) => {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const key = form.dataset.catalog;
        const cfg = CATALOG_CONFIG[key];
        const input = form.querySelector("input");
        const nombre = input.value.trim();
        if (!nombre) return;

        try {
          const created = await apiFetch(cfg.endpoint, {
            method: "POST",
            body: JSON.stringify({ nombre }),
          });
          input.value = "";
          showToast(`Se agregó "${created.nombre}".`, "success");
          await loadCatalogs();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  }

  // ---------- Productos ----------
  function findCatalogName(key, id) {
    if (id === null || id === undefined) return "—";
    const match = state.catalogs[key].find((item) => item.id === id);
    return match ? match.nombre : `#${id}`;
  }

  function toggleDynamicProductFields() {
    const tipo = document.getElementById("prod-tipo").value;
    const isEditorial = EDITORIAL_TYPES.has(tipo);

    document.getElementById("fields-editorial").classList.toggle("hidden", !isEditorial);
    document.getElementById("fields-collectible").classList.toggle("hidden", isEditorial);

    document.getElementById("prod-editorial").required = isEditorial;
    document.getElementById("prod-tomo").required = isEditorial;
    document.getElementById("prod-marca").required = !isEditorial;
  }

  function resetProductForm() {
    state.editingProductId = null;
    document.getElementById("product-form").reset();
    document.getElementById("product-id").value = "";
    document.getElementById("prod-stock").value = "0";
    document.getElementById("product-form-title").textContent = "Nuevo Producto";
    document.getElementById("product-edit-badge").classList.add("hidden");
    document.getElementById("btn-product-submit").textContent = "Crear producto";
    document.getElementById("btn-product-cancel").classList.add("hidden");
    toggleDynamicProductFields();
  }

  function populateProductFormForEdit(product) {
    state.editingProductId = product.id;
    document.getElementById("product-id").value = product.id;
    document.getElementById("prod-titulo").value = product.titulo_nombre || "";
    document.getElementById("prod-tipo").value = product.tipo_producto || "Manga";
    document.getElementById("prod-franquicia").value = product.id_franquicia || "";
    document.getElementById("prod-precio").value = product.precio_venta ?? "";
    document.getElementById("prod-stock").value = product.stock_actual ?? 0;
    document.getElementById("prod-descripcion").value = product.descripcion || "";
    document.getElementById("prod-editorial").value = product.id_editorial || "";
    document.getElementById("prod-demografia").value = product.id_demografia || "";
    document.getElementById("prod-tomo").value = product.numero_tomo || "";
    document.getElementById("prod-isbn").value = product.isbn || "";
    document.getElementById("prod-marca").value = product.marca_fabricante || "";

    toggleDynamicProductFields();

    document.getElementById("product-form-title").textContent = "Editar Producto";
    const editBadge = document.getElementById("product-edit-badge");
    editBadge.textContent = `ID #${product.id}`;
    editBadge.classList.remove("hidden");
    document.getElementById("btn-product-submit").textContent = "Guardar cambios";
    document.getElementById("btn-product-cancel").classList.remove("hidden");
    document.getElementById("product-form").scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function buildProductPayload() {
    const tipo = document.getElementById("prod-tipo").value;
    const isEditorial = EDITORIAL_TYPES.has(tipo);
    const demografiaRaw = document.getElementById("prod-demografia").value;
    const editorialRaw = document.getElementById("prod-editorial").value;
    const descripcion = document.getElementById("prod-descripcion").value.trim();

    return {
      titulo_nombre: document.getElementById("prod-titulo").value.trim(),
      tipo_producto: tipo,
      id_franquicia: Number(document.getElementById("prod-franquicia").value),
      precio_venta: document.getElementById("prod-precio").value,
      stock_actual: Number(document.getElementById("prod-stock").value),
      descripcion: descripcion || null,
      id_editorial: isEditorial && editorialRaw ? Number(editorialRaw) : null,
      id_demografia: isEditorial && demografiaRaw ? Number(demografiaRaw) : null,
      numero_tomo: isEditorial ? (document.getElementById("prod-tomo").value.trim() || null) : null,
      isbn: isEditorial ? (document.getElementById("prod-isbn").value.trim() || null) : null,
      marca_fabricante: !isEditorial ? (document.getElementById("prod-marca").value.trim() || null) : null,
    };
  }

  function formatMoney(value) {
    const num = Number(value);
    if (Number.isNaN(num)) return String(value ?? "");
    return new Intl.NumberFormat("es-AR", {
      style: "currency",
      currency: "ARS",
      minimumFractionDigits: 2,
    }).format(num);
  }

  function createStockCell(stockActual) {
    const num = Number(stockActual ?? 0);
    if (num === 0) {
      return createEl("td", { className: "mono" }, [
        createEl("span", {
          className: "stock-pill stock-critical",
          text: num,
          attrs: { title: "Sin stock (crítico)" },
        }),
      ]);
    }
    if (num <= 3) {
      return createEl("td", { className: "mono" }, [
        createEl("span", {
          className: "stock-pill stock-warning",
          text: num,
          attrs: { title: "Stock bajo" },
        }),
      ]);
    }
    return createEl("td", { className: "mono", text: num });
  }

  function renderProductsTable(data) {
    const tbody = document.getElementById("products-tbody");
    const totalEl = document.getElementById("products-total");
    const pageInfoEl = document.getElementById("pagination-info");
    const prevBtn = document.getElementById("btn-prev-page");
    const nextBtn = document.getElementById("btn-next-page");

    state.totalPages = data.total_pages || 1;
    totalEl.textContent = `Total: ${data.total} producto${data.total === 1 ? "" : "s"}`;
    pageInfoEl.textContent =
      data.total > 0 ? `Página ${data.page} de ${data.total_pages}` : "Sin resultados";
    prevBtn.disabled = !data.has_prev;
    nextBtn.disabled = !data.has_next;

    tbody.replaceChildren();
    if (!data.items || data.items.length === 0) {
      tbody.appendChild(
        createEl("tr", {}, [
          createEl("td", {
            className: "empty-cell",
            text: "No se encontraron productos con los filtros actuales.",
            attrs: { colspan: "8" },
          }),
        ])
      );
      return;
    }

    data.items.forEach((p) => {
      state.productsLookup.set(p.id, p);
      const isEditorial = EDITORIAL_TYPES.has(p.tipo_producto);
      const primaryDetail = isEditorial
        ? `${findCatalogName("publishers", p.id_editorial)}${p.numero_tomo ? ` · Tomo ${p.numero_tomo}` : ""}`
        : p.marca_fabricante || "—";
      const secondaryDetail = isEditorial
        ? [
            p.id_demografia ? findCatalogName("demographics", p.id_demografia) : null,
            p.isbn ? `ISBN ${p.isbn}` : null,
          ]
            .filter(Boolean)
            .join(" · ")
        : "";

      const detailCell = createEl("td", {}, [
        createEl("span", { text: primaryDetail }),
        secondaryDetail ? createEl("span", { className: "sub-detail", text: secondaryDetail }) : null,
      ]);

      const row = createEl("tr", {}, [
        createEl("td", { className: "mono", text: `#${p.id}` }),
        createEl("td", { text: p.titulo_nombre }),
        createEl("td", {}, [createEl("span", { className: "badge badge-neutral", text: p.tipo_producto })]),
        createEl("td", { text: findCatalogName("franchises", p.id_franquicia) }),
        detailCell,
        createEl("td", { className: "mono", text: formatMoney(p.precio_venta) }),
        createStockCell(p.stock_actual),
        createEl("td", {}, [
          createEl("div", { className: "row-actions" }, [
            createEl("button", {
              className: "btn btn-secondary btn-xs",
              text: "Editar",
              attrs: { type: "button" },
              onClick: () => populateProductFormForEdit(p),
            }),
            createEl("button", {
              className: "btn btn-danger btn-xs",
              text: "Eliminar",
              attrs: { type: "button" },
              onClick: () => deleteProduct(p),
            }),
          ]),
        ]),
      ]);
      tbody.appendChild(row);
    });
  }

  async function loadProducts() {
    const params = new URLSearchParams({
      page: String(state.page),
      limit: String(state.limit),
    });
    const search = document.getElementById("filter-search").value.trim();
    const tipo = document.getElementById("filter-tipo").value;
    const editorial = document.getElementById("filter-editorial").value;
    const franquicia = document.getElementById("filter-franquicia").value;
    const tomo = document.getElementById("filter-tomo").value.trim();

    if (search) params.set("search", search);
    if (tipo) params.set("tipo_producto", tipo);
    if (editorial) params.set("id_editorial", editorial);
    if (franquicia) params.set("id_franquicia", franquicia);
    if (tomo) params.set("numero_tomo", tomo);

    try {
      const data = await apiFetch(`/products/search?${params.toString()}`);
      renderProductsTable(data);
    } catch (err) {
      showToast(`Error buscando productos: ${err.message}`, "error");
    }
  }

  async function deleteProduct(product) {
    if (!confirm(`¿Eliminar el producto "${product.titulo_nombre}" (#${product.id})?`)) return;
    try {
      await apiFetch(`/products/${product.id}`, { method: "DELETE" });
      state.productsLookup.delete(product.id);
      if (state.editingProductId === product.id) {
        resetProductForm();
      }
      showToast(`Producto "${product.titulo_nombre}" eliminado.`, "success");
      await loadProducts();
      if (isStaffUser()) {
        await loadReportsData({ silent: true });
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function setupProductsUI() {
    document.getElementById("prod-tipo").addEventListener("change", toggleDynamicProductFields);
    document.getElementById("btn-product-cancel").addEventListener("click", resetProductForm);

    document.getElementById("product-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const payload = buildProductPayload();
      const isEdit = state.editingProductId !== null;
      const endpoint = isEdit ? `/products/${state.editingProductId}` : "/products/";
      const method = isEdit ? "PUT" : "POST";

      try {
        const saved = await apiFetch(endpoint, {
          method,
          body: JSON.stringify(payload),
        });
        showToast(
          isEdit
            ? `Producto #${saved.id} "${saved.titulo_nombre}" actualizado.`
            : `Producto #${saved.id} "${saved.titulo_nombre}" creado.`,
          "success"
        );
        resetProductForm();
        await loadProducts();
        if (isStaffUser()) {
          await loadReportsData({ silent: true });
        }
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    document.getElementById("product-search-form").addEventListener("submit", (e) => {
      e.preventDefault();
      state.page = 1;
      loadProducts();
    });

    document.getElementById("btn-clear-filters").addEventListener("click", () => {
      document.getElementById("product-search-form").reset();
      state.page = 1;
      loadProducts();
    });

    document.getElementById("btn-prev-page").addEventListener("click", () => {
      if (state.page > 1) {
        state.page -= 1;
        loadProducts();
      }
    });

    document.getElementById("btn-next-page").addEventListener("click", () => {
      if (state.page < state.totalPages) {
        state.page += 1;
        loadProducts();
      }
    });

    toggleDynamicProductFields();
  }

  // ---------- Movimientos de Stock ----------
  function formatDateTime(isoString) {
    if (!isoString) return "—";
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return isoString;
    return new Intl.DateTimeFormat("es-AR", {
      dateStyle: "short",
      timeStyle: "short",
    }).format(date);
  }

  function getMovementBadgeClass(tipo) {
    const normalized = String(tipo || "").toLowerCase();
    if (normalized === "ingreso") return "badge badge-ingreso";
    if (normalized === "venta") return "badge badge-venta";
    return "badge badge-ajuste";
  }

  function renderStockProductOptions(products) {
    const selectEl = document.getElementById("stock-producto");
    const prev = selectEl.value;
    selectEl.replaceChildren();

    if (!products || products.length === 0) {
      selectEl.appendChild(createEl("option", { text: "No hay productos disponibles", attrs: { value: "" } }));
      return;
    }

    products.forEach((p) => {
      state.productsLookup.set(p.id, p);
      selectEl.appendChild(
        createEl("option", {
          text: `#${p.id} — ${p.titulo_nombre} (Stock: ${p.stock_actual})`,
          attrs: { value: p.id },
        })
      );
    });

    if (prev && [...selectEl.options].some((o) => o.value === prev)) {
      selectEl.value = prev;
    }
  }

  function renderStockMovements(movements) {
    const tbody = document.getElementById("stock-tbody");
    tbody.replaceChildren();

    if (!movements || movements.length === 0) {
      tbody.appendChild(
        createEl("tr", {}, [
          createEl("td", {
            className: "empty-cell",
            text: "No hay movimientos registrados.",
            attrs: { colspan: "6" },
          }),
        ])
      );
      return;
    }

    movements.forEach((m) => {
      const product = state.productsLookup.get(m.id_producto);
      const productLabel = product ? product.titulo_nombre : `Producto #${m.id_producto}`;

      const row = createEl("tr", {}, [
        createEl("td", { className: "mono", text: `#${m.id}` }),
        createEl("td", { text: productLabel }),
        createEl("td", {}, [
          createEl("span", { className: getMovementBadgeClass(m.tipo_movimiento), text: m.tipo_movimiento }),
        ]),
        createEl("td", { className: "mono", text: m.cantidad }),
        createEl("td", { className: "mono", text: `#${m.id_usuario}` }),
        createEl("td", { text: formatDateTime(m.fecha_movimiento) }),
      ]);
      tbody.appendChild(row);
    });
  }

  async function loadStockData() {
    try {
      const [products, movements] = await Promise.all([
        apiFetch("/products/?limit=100"),
        apiFetch("/stock/movements"),
      ]);
      renderStockProductOptions(products);
      renderStockMovements(movements);
    } catch (err) {
      showToast(`Error cargando movimientos de stock: ${err.message}`, "error");
    }
  }

  function setupStockUI() {
    document.getElementById("btn-refresh-stock").addEventListener("click", loadStockData);

    document.getElementById("stock-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const idProducto = Number(document.getElementById("stock-producto").value);
      const tipoMovimiento = document.getElementById("stock-tipo").value;
      const cantidad = Number(document.getElementById("stock-cantidad").value);

      if (!idProducto || cantidad <= 0) {
        showToast("Seleccioná un producto y una cantidad mayor a 0.", "error");
        return;
      }

      try {
        const created = await apiFetch("/stock/movements", {
          method: "POST",
          body: JSON.stringify({
            id_producto: idProducto,
            tipo_movimiento: tipoMovimiento,
            cantidad,
          }),
        });
        showToast(
          `Movimiento #${created.id} (${created.tipo_movimiento} x${created.cantidad}) registrado.`,
          "success"
        );
        document.getElementById("stock-cantidad").value = "1";
        const tasks = [loadStockData(), loadProducts()];
        if (isStaffUser()) {
          tasks.push(loadReportsData({ silent: true }));
        }
        await Promise.all(tasks);
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  // ---------- Alertas & Reportes (Sprint 12 & 13) ----------
  function getReportsThreshold() {
    const input = document.getElementById("reports-threshold");
    const parsed = Number.parseInt(input?.value ?? "3", 10);
    if (Number.isNaN(parsed) || parsed < 0) return 3;
    return parsed;
  }

  function renderReportsAuthState() {
    const noticeEl = document.getElementById("reports-auth-notice");
    const contentEl = document.getElementById("reports-staff-content");
    const tabBadge = document.getElementById("alerts-tab-badge");
    const staff = isStaffUser();

    if (noticeEl) noticeEl.classList.toggle("hidden", staff);
    if (contentEl) contentEl.classList.toggle("hidden", !staff);
    if (tabBadge && !staff) {
      tabBadge.classList.add("hidden");
      tabBadge.textContent = "0";
    }
  }

  function updateAlertsTabBadge(alerts) {
    const badge = document.getElementById("alerts-tab-badge");
    if (!badge) return;
    if (!isStaffUser()) {
      badge.classList.add("hidden");
      return;
    }

    const list = Array.isArray(alerts) ? alerts : [];
    const count = list.length;
    const hasCritical = list.some((a) => a.nivel_alerta === "CRITICO");

    badge.textContent = String(count);
    badge.className =
      count === 0 ? "badge badge-neutral" : hasCritical ? "badge badge-critico" : "badge badge-bajo";
  }

  function renderInventorySummary(summary, threshold) {
    document.getElementById("kpi-total-productos").textContent = String(summary?.total_productos ?? 0);
    document.getElementById("kpi-total-unidades").textContent = String(summary?.total_unidades ?? 0);
    document.getElementById("kpi-valor-inventario").textContent = formatMoney(
      summary?.valor_total_inventario ?? 0
    );
    document.getElementById("kpi-alertas-resumen").textContent = `${summary?.productos_stock_bajo ?? 0} / ${
      summary?.productos_sin_stock ?? 0
    }`;
    document.getElementById("kpi-alertas-sub").textContent = `Stock bajo (≤ ${
      summary?.umbral_stock_bajo ?? threshold
    }) · Sin stock`;

    renderBreakdownTable(summary?.desglose_por_tipo || []);
  }

  function renderBreakdownTable(rows) {
    const tbody = document.getElementById("breakdown-tbody");
    tbody.replaceChildren();

    if (!rows || rows.length === 0) {
      tbody.appendChild(
        createEl("tr", {}, [
          createEl("td", {
            className: "empty-cell",
            text: "No hay productos en el inventario.",
            attrs: { colspan: "4" },
          }),
        ])
      );
      return;
    }

    rows.forEach((item) => {
      tbody.appendChild(
        createEl("tr", {}, [
          createEl("td", {}, [createEl("span", { className: "badge badge-neutral", text: item.tipo_producto })]),
          createEl("td", { className: "mono", text: item.cantidad_productos }),
          createEl("td", { className: "mono", text: item.total_unidades }),
          createEl("td", { className: "mono", text: formatMoney(item.valor_monetario) }),
        ])
      );
    });
  }

  function renderTopSellingTable(rows) {
    const tbody = document.getElementById("top-selling-tbody");
    tbody.replaceChildren();

    if (!rows || rows.length === 0) {
      tbody.appendChild(
        createEl("tr", {}, [
          createEl("td", {
            className: "empty-cell",
            text: "No hay ventas registradas todavía.",
            attrs: { colspan: "6" },
          }),
        ])
      );
      return;
    }

    rows.forEach((item) => {
      tbody.appendChild(
        createEl("tr", {}, [
          createEl("td", { text: item.titulo_nombre }),
          createEl("td", {}, [createEl("span", { className: "badge badge-neutral", text: item.tipo_producto })]),
          createEl("td", { className: "mono", text: item.total_vendido }),
          createEl("td", { className: "mono", text: item.cantidad_operaciones }),
          createEl("td", { className: "mono", text: formatMoney(item.ingresos_estimados) }),
          createStockCell(item.stock_actual),
        ])
      );
    });
  }

  async function restockFromAlert(productId) {
    switchTab("stock");
    await loadStockData();
    const productSelect = document.getElementById("stock-producto");
    const tipoSelect = document.getElementById("stock-tipo");
    const qtyInput = document.getElementById("stock-cantidad");

    if (productSelect && [...productSelect.options].some((opt) => opt.value === String(productId))) {
      productSelect.value = String(productId);
    }
    if (tipoSelect) {
      tipoSelect.value = "Ingreso";
    }
    if (qtyInput) {
      qtyInput.focus();
    }
    document.getElementById("stock-form")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderLowStockTable(alerts) {
    const tbody = document.getElementById("low-stock-tbody");
    const countBadge = document.getElementById("low-stock-count");
    const list = Array.isArray(alerts) ? alerts : [];
    const hasCritical = list.some((a) => a.nivel_alerta === "CRITICO");

    countBadge.textContent = `${list.length} alerta${list.length === 1 ? "" : "s"}`;
    countBadge.className =
      list.length === 0 ? "badge badge-neutral" : hasCritical ? "badge badge-critico" : "badge badge-bajo";

    tbody.replaceChildren();
    if (list.length === 0) {
      tbody.appendChild(
        createEl("tr", {}, [
          createEl("td", {
            className: "empty-cell",
            text: "No hay productos por debajo del umbral configurado.",
            attrs: { colspan: "7" },
          }),
        ])
      );
      return;
    }

    list.forEach((alert) => {
      const prod = alert.producto || {};
      const isCritico = alert.nivel_alerta === "CRITICO";
      const levelClass = isCritico ? "badge badge-critico" : "badge badge-bajo";

      tbody.appendChild(
        createEl("tr", {}, [
          createEl("td", { className: "mono", text: `#${prod.id ?? "?"}` }),
          createEl("td", { text: prod.titulo_nombre || "Producto" }),
          createEl("td", {}, [
            createEl("span", { className: "badge badge-neutral", text: prod.tipo_producto || "—" }),
          ]),
          createStockCell(alert.stock_actual),
          createEl("td", {}, [createEl("span", { className: levelClass, text: alert.nivel_alerta })]),
          createEl("td", { text: alert.mensaje }),
          createEl("td", {}, [
            createEl("button", {
              className: "btn btn-primary btn-xs",
              text: "Reponer",
              attrs: { type: "button" },
              onClick: () => restockFromAlert(prod.id),
            }),
          ]),
        ])
      );
    });
  }

  async function loadReportsData({ silent = false } = {}) {
    if (!isStaffUser()) {
      renderReportsAuthState();
      return;
    }

    const threshold = getReportsThreshold();
    try {
      const [summary, alerts, topSelling] = await Promise.all([
        apiFetch(`/reports/inventory-summary?threshold=${encodeURIComponent(threshold)}`),
        apiFetch(`/products/low-stock?threshold=${encodeURIComponent(threshold)}&limit=100`),
        apiFetch("/reports/top-selling?limit=10"),
      ]);

      renderInventorySummary(summary, threshold);
      renderLowStockTable(alerts);
      renderTopSellingTable(topSelling);
      updateAlertsTabBadge(alerts);
    } catch (err) {
      if (!silent) {
        showToast(`Error cargando alertas y reportes: ${err.message}`, "error");
      }
    }
  }

  async function exportInventoryCsv() {
    if (!isStaffUser()) {
      showToast("Necesitás iniciar sesión como Admin o Empleado para exportar el CSV.", "error");
      return;
    }

    const threshold = getReportsThreshold();
    try {
      const response = await fetch(
        `${API_BASE}/reports/inventory-export?format=csv&threshold=${encodeURIComponent(threshold)}`,
        {
          headers: {
            Authorization: `Bearer ${state.token}`,
          },
        }
      );

      if (!response.ok) {
        let errorPayload = null;
        try {
          errorPayload = await response.json();
        } catch {
          errorPayload = null;
        }
        throw new Error(formatApiError(errorPayload, response.status));
      }

      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "inventario_reporte.csv";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      showToast("Reporte CSV descargado (inventario_reporte.csv).", "success");
    } catch (err) {
      showToast(`Error exportando CSV: ${err.message}`, "error");
    }
  }

  function setupReportsUI() {
    document.getElementById("btn-refresh-reports").addEventListener("click", () => {
      loadReportsData();
    });
    document.getElementById("reports-threshold").addEventListener("change", () => {
      loadReportsData();
    });
    document.getElementById("btn-export-csv").addEventListener("click", exportInventoryCsv);
  }

  // ---------- Inicialización ----------
  async function init() {
    setupAuthUI();
    setupTabs();
    setupCatalogForms();
    setupProductsUI();
    setupStockUI();
    setupReportsUI();

    await validateSessionOnLoad();
    await loadCatalogs();
    const initialTasks = [loadProducts(), loadStockData()];
    if (isStaffUser()) {
      initialTasks.push(loadReportsData({ silent: true }));
    }
    await Promise.all(initialTasks);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
