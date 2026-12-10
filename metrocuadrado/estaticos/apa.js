(() => {
  "use strict";

  function establecerEstado(formulario, mensaje) {
    const estado =
      formulario.querySelector("#apa-estado") ||
      formulario.querySelector(".apa-estado");
    if (estado) {
      estado.textContent = mensaje || "";
    }
  }

  function fijarEstadoPill(texto, estado) {
    const strip = document.querySelector("#asistente-apa");
    const pill = document.querySelector("[data-apa-pill]");
    if (strip && estado) {
      strip.dataset.estado = estado;
    }
    if (pill && texto) {
      pill.textContent = texto;
    }
  }

  function leerMemoriaApa() {
    const coincidencia = document.cookie
      .split(";")
      .map((parte) => parte.trim())
      .find((parte) => parte.startsWith("apa_memoria="));
    if (!coincidencia) {
      return null;
    }
    try {
      const datos = JSON.parse(
        decodeURIComponent(coincidencia.slice("apa_memoria=".length))
      );
      return datos && typeof datos.texto === "string" ? datos : null;
    } catch (errorMemoria) {
      return null;
    }
  }

  function agregarSiHay(parametros, clave, valor) {
    if (valor !== null && valor !== undefined && valor !== "") {
      parametros.set(clave, String(valor));
    }
  }

  function mapearParametros(filtros, texto) {
    const parametros = new URLSearchParams();
    agregarSiHay(parametros, "costo_min", filtros.costo_min);
    agregarSiHay(parametros, "costo_max", filtros.costo_max);
    agregarSiHay(parametros, "habitaciones_min", filtros.habitaciones_min);
    agregarSiHay(parametros, "habitaciones_max", filtros.habitaciones_max);
    agregarSiHay(parametros, "banos_min", filtros.banos_min);
    agregarSiHay(parametros, "banos_max", filtros.banos_max);
    if (Array.isArray(filtros.barrios) && filtros.barrios.length > 0) {
      agregarSiHay(parametros, "barrio", filtros.barrios[0]);
    }
    // /resultados recibe un solo estrato: si estrato_min y estrato_max difieren,
    // se usa estrato_min y se omite estrato_max.
    agregarSiHay(parametros, "estrato", filtros.estrato_min);
    if (filtros.amoblado === true) {
      parametros.set("amoblado", "true");
    } else if (filtros.amoblado === false) {
      parametros.set("amoblado", "false");
    }
    if (filtros.mascotas === true) {
      parametros.set("mascotas", "true");
    } else if (filtros.mascotas === false) {
      parametros.set("mascotas", "false");
    }
    if (
      Array.isArray(filtros.palabras_clave) &&
      filtros.palabras_clave.length > 0
    ) {
      const palabra = filtros.palabras_clave.join(" ").trim();
      if (palabra) {
        parametros.set("palabra", palabra);
      }
    }
    parametros.set("consulta", texto);
    return parametros;
  }

  function entradaApa(formulario) {
    return (
      formulario.querySelector("#texto-apa") ||
      formulario.querySelector("#texto-apa-strip") ||
      formulario.querySelector('input[name="texto"]')
    );
  }

  document
    .querySelectorAll("#form-apa, #form-apa-strip")
    .forEach((formulario) => {
    async function procesarEnvioApa(evento) {
      evento.preventDefault();
      if (formulario.dataset.enviando === "true") {
        return;
      }
      const entrada = entradaApa(formulario);
      const boton = formulario.querySelector('button[type="submit"]');
      const texto = entrada ? entrada.value.trim() : "";
      if (!texto) {
        establecerEstado(
          formulario,
          "Escribe una frase para interpretarla, por ejemplo: apartamento de 2 habitaciones amoblado hasta 1,5 millones."
        );
        if (entrada) {
          entrada.focus();
        }
        return;
      }
      let memoriaApa = null;
      let esAjuste = false;
      try {
        memoriaApa = leerMemoriaApa();
      } catch (errorMemoria) {
        memoriaApa = null;
      }
      try {
        esAjuste = Boolean(
          memoriaApa &&
            memoriaApa.texto &&
            memoriaApa.texto !== texto &&
            /^\s*(mejor|pero|sin\b|que no|ahora\b|no,)/i.test(texto)
        );
      } catch (errorAjuste) {
        esAjuste = false;
      }
      const textoEnvio = esAjuste
        ? memoriaApa.texto + ", " + texto
        : texto;
      const textoBoton = boton ? boton.textContent.trim() : "";
      formulario.dataset.enviando = "true";
      if (boton) {
        boton.disabled = true;
        boton.textContent = "Interpretando\u2026";
      }
      establecerEstado(
        formulario,
        esAjuste
          ? "Ajustando tu \u00faltima b\u00fasqueda\u2026"
          : "Interpretando tu frase\u2026"
      );
      fijarEstadoPill("Interpretando", "interpretando");
      try {
        const respuesta = await fetch("/api/interpretar", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ texto: textoEnvio }),
        });
        if (!respuesta.ok) {
          throw new Error("Respuesta no v\u00e1lida del servidor.");
        }
        const filtros = await respuesta.json();
        try {
          document.cookie =
            "apa_memoria=" +
            encodeURIComponent(
              JSON.stringify({ texto: textoEnvio, filtros: filtros || {} })
            ) +
            "; path=/; max-age=604800; SameSite=Lax";
        } catch (errorMemoria) {
          // La memoria es opcional; la búsqueda continúa sin ella.
        }
        const parametros = mapearParametros(filtros || {}, textoEnvio);
        window.location.href = "/resultados?" + parametros.toString();
      } catch (error) {
        establecerEstado(
          formulario,
          "No pudimos interpretar tu frase. Revisa tu conexi\u00f3n e int\u00e9ntalo de nuevo."
        );
        fijarEstadoPill("Revisar", "error");
        formulario.dataset.enviando = "false";
        if (boton) {
          boton.disabled = false;
          boton.textContent = textoBoton;
        }
      }
    }

    formulario.addEventListener("submit", procesarEnvioApa);
    const botonEnviar = formulario.querySelector('button[type="submit"]');
    if (botonEnviar) {
      botonEnviar.addEventListener("click", procesarEnvioApa);
    }
  });

  document.querySelectorAll(".filter-form").forEach((formulario) => {
    const boton = formulario.querySelector('button[type="submit"]');
    if (!boton) {
      return;
    }
    const criterios = Array.from(
      formulario.querySelectorAll("input, select")
    ).filter(
      (campo) =>
        campo.type !== "hidden" && campo.name !== "orden" && campo.name !== "pagina"
    );
    function hayCriterios() {
      return criterios.some((campo) => String(campo.value || "").trim() !== "");
    }
    function refrescarBoton() {
      const activo = hayCriterios();
      boton.disabled = !activo;
      const ayuda = formulario.querySelector("#filtro-ayuda");
      if (ayuda) {
        ayuda.hidden = activo;
      }
    }
    criterios.forEach((campo) => {
      campo.addEventListener("input", refrescarBoton);
      campo.addEventListener("change", refrescarBoton);
    });
    formulario.addEventListener("submit", (evento) => {
      if (!hayCriterios()) {
        evento.preventDefault();
        refrescarBoton();
        const primero = criterios[0];
        if (primero) {
          primero.focus();
        }
      }
    });
    refrescarBoton();
  });

  document.querySelectorAll(".apa-ejemplo").forEach((boton) => {
    boton.addEventListener("click", () => {
      const entrada = document.querySelector(
        "#texto-apa, #texto-apa-strip"
      );
      if (!entrada) {
        return;
      }
      entrada.value = boton.dataset.texto || boton.textContent.trim();
      entrada.focus();
    });
  });

  const burbujaApa = document.querySelector("#apa-burbuja");
  const asideApa = document.querySelector("#asistente-apa");
  const estadoAside = asideApa
    ? asideApa.querySelector("[data-apa-status]")
    : null;
  if (burbujaApa && asideApa) {
    let abierto = true;

    function aplicarAbierto(valor) {
      abierto = valor;
      asideApa.classList.toggle("is-cerrado", !abierto);
      asideApa.classList.toggle("is-abierto", abierto);
      burbujaApa.setAttribute("aria-expanded", String(abierto));
      burbujaApa.textContent = abierto ? "Ocultar" : "Mostrar";
    }

    aplicarAbierto(true);
    burbujaApa.addEventListener("click", () => aplicarAbierto(!abierto));
    document.querySelectorAll("[data-apa-ir]").forEach((boton) => {
      boton.addEventListener("click", () => {
        const entrada = document.querySelector(
          "#texto-apa, #texto-apa-strip"
        );
        if (entrada) {
          entrada.scrollIntoView({ block: "center" });
          entrada.focus();
        } else {
          window.location.href = "/#titulo-apa";
        }
      });
    });
    document.addEventListener("htmx:afterSwap", () => {
      if (document.querySelector(".favorite-bubble")) {
        fijarEstadoPill("Guardado", "completado");
      }
    });

    function textoTrabajo(nodo) {
      if (!nodo) {
        return "";
      }
      const resultado = nodo.querySelector(".progress-result");
      if (resultado && resultado.textContent.trim()) {
        return resultado.textContent.replace(/\s+/g, " ").trim();
      }
      const alerta = nodo.querySelector(".alert");
      if (alerta && alerta.textContent.trim()) {
        return alerta.textContent.replace(/\s+/g, " ").trim();
      }
      const mensaje = nodo.querySelector("strong");
      const partes = [];
      if (mensaje && mensaje.textContent.trim()) {
        partes.push(mensaje.textContent.replace(/\s+/g, " ").trim());
      }
      const porcentaje = nodo.querySelector(
        '.progress-percent, [role="progressbar"]'
      );
      const valor =
        porcentaje && porcentaje.getAttribute("aria-valuenow")
          ? porcentaje.getAttribute("aria-valuenow") + "%"
          : porcentaje
            ? porcentaje.textContent.replace(/\s+/g, " ").trim()
            : "";
      if (valor && !partes.join(" ").includes(valor)) {
        partes.push(valor);
      }
      const posicion = nodo.querySelector(".status-pill");
      if (posicion && posicion.textContent.trim()) {
        partes.push(posicion.textContent.replace(/\s+/g, " ").trim());
      }
      return partes.join(" · ");
    }

    function actualizarDesdeTrabajo() {
      const nodo =
        document.querySelector("#estado-trabajo") ||
        document.querySelector("#progreso");
      const texto = textoTrabajo(nodo);
      if (texto && estadoAside && estadoAside.textContent !== texto) {
        estadoAside.textContent = texto;
      }
      const contenedorProgreso = asideApa.querySelector("[data-apa-progress]");
      const rellenoProgreso =
        contenedorProgreso &&
        contenedorProgreso.querySelector("[data-apa-progress-bar]");
      const barra = nodo && nodo.querySelector('[role="progressbar"]');
      const valor = barra ? barra.getAttribute("aria-valuenow") : null;
      if (contenedorProgreso && rellenoProgreso && valor !== null) {
        contenedorProgreso.hidden = false;
        rellenoProgreso.style.width = valor + "%";
      } else if (contenedorProgreso) {
        contenedorProgreso.hidden = true;
      }
      if (nodo && nodo.querySelector(".progress-result")) {
        fijarEstadoPill("Completado", "completado");
        aplicarAbierto(true);
      } else if (nodo && nodo.querySelector(".alert")) {
        fijarEstadoPill("Revisar", "error");
        aplicarAbierto(true);
      } else if (nodo && nodo.querySelector(".status-pill")) {
        fijarEstadoPill("En cola", "interpretando");
      } else if (nodo && valor !== null) {
        fijarEstadoPill("Capturando RPA", "ejecutando");
      }
    }

    if ("MutationObserver" in window) {
      const observados = new Set();
      const observador = new MutationObserver(() => {
        actualizarDesdeTrabajo();
        conectarObservador();
      });
      function conectarObservador() {
        document
          .querySelectorAll("#progreso, #estado-trabajo")
          .forEach((nodo) => {
            if (!observados.has(nodo)) {
              observador.observe(nodo, {
                childList: true,
                subtree: true,
                characterData: true,
              });
              observados.add(nodo);
            }
          });
      }
      conectarObservador();
      actualizarDesdeTrabajo();
    }
  }

  // ---- Filtros manuales colapsables ----
  const btnToggle = document.getElementById("filter-toggle");
  const formFiltros = document.getElementById("filtros-manuales");
  const badgeFiltros = document.getElementById("filter-count");

  function contarFiltrosActivos() {
    if (!formFiltros) return 0;
    const campos = formFiltros.querySelectorAll("input, select");
    let n = 0;
    campos.forEach((c) => {
      const v = String(c.value || "").trim();
      if (
        v !== "" &&
        c.name !== "orden" &&
        c.name !== "pagina" &&
        c.name !== "por_pagina"
      ) {
        n++;
      }
    });
    return n;
  }

  function actualizarBadgeFiltros() {
    if (!badgeFiltros) return;
    const n = contarFiltrosActivos();
    badgeFiltros.textContent = n;
    if (btnToggle) {
      btnToggle.setAttribute(
        "aria-label",
        n === 0 ? "Filtros manuales" : n + " filtros activos"
      );
    }
  }

  if (btnToggle && formFiltros) {
    btnToggle.addEventListener("click", () => {
      const abierto = btnToggle.getAttribute("aria-expanded") === "true";
      btnToggle.setAttribute("aria-expanded", String(!abierto));
      formFiltros.classList.toggle("collapsed", abierto);
      if (!abierto) actualizarBadgeFiltros();
    });
  }

  if (formFiltros) {
    formFiltros.querySelectorAll("input, select").forEach((c) => {
      c.addEventListener("change", actualizarBadgeFiltros);
      c.addEventListener("input", actualizarBadgeFiltros);
    });
  }

  actualizarBadgeFiltros();
})();
