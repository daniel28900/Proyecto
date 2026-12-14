(() => {
  // Oculto los mensajes temporales después de dar tiempo para leerlos.
  function ocultarMensajesTemporales() {
    document.querySelectorAll(".aviso, .aviso-perfil, .mensaje").forEach(function (mensaje) {
      window.setTimeout(function () {
        mensaje.classList.add("mensaje-desvaneciendo");
        window.setTimeout(function () {
          mensaje.remove();
        }, 300);
      }, 5000);
    });
  }

  // Espero a que el contenido de la página exista antes de buscar los mensajes.
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", ocultarMensajesTemporales, { once: true });
  } else {
    ocultarMensajesTemporales();
  }

  // Busco los botones, el fondo y el panel del menú
  const botonAbrirMenu = document.getElementById("abrir-menu");
  const botonCerrarMenu = document.getElementById("cerrar-menu");
  const fondoMenu = document.getElementById("fondo-menu");
  const menuLateral = document.getElementById("menu-lateral");
  const enlacePerfil = document.getElementById("perfil-menu");

  // No activo el menú si la página no tiene todos sus elementos
  if (!botonAbrirMenu || !botonCerrarMenu || !fondoMenu || !menuLateral) {
    return;
  }

  // Pido el nombre de la cuenta para actualizar los enlaces
  if (enlacePerfil) {
    fetch("/api/usuario-actual")
      .then(function (respuestaHTTP) {
        if (!respuestaHTTP.ok) {
          throw new Error("No se pudo cargar el nombre de la cuenta.");
        }
        return respuestaHTTP.json();
      })
      .then(function (datosUsuario) {
        if (datosUsuario.authenticated) {
          enlacePerfil.textContent = datosUsuario.name;
          document.querySelectorAll(".navegacion .enlace-acceso").forEach(function (enlace) {
            enlace.hidden = true;
          });
        }
      })
      .catch(function (errorDeCarga) {
        console.error(errorDeCarga);
      });
  }

  // Actualizo el panel, el fondo y el estado accesible
  function cambiarEstadoMenu(abierto) {
    menuLateral.classList.toggle("abierta", abierto);
    menuLateral.setAttribute("aria-hidden", String(!abierto));
    menuLateral.inert = !abierto;
    botonAbrirMenu.setAttribute("aria-expanded", String(abierto));
    fondoMenu.hidden = !abierto;

    if (abierto) {
      botonCerrarMenu.focus();
    } else {
      botonAbrirMenu.focus();
    }
  }

  // Abro y cierro el panel con los botones, el fondo o Escape
  botonAbrirMenu.addEventListener("click", function () {
    cambiarEstadoMenu(true);
  });
  botonCerrarMenu.addEventListener("click", function () {
    cambiarEstadoMenu(false);
  });
  fondoMenu.addEventListener("click", function () {
    cambiarEstadoMenu(false);
  });
  document.addEventListener("keydown", function (evento) {
    if (evento.key === "Escape" && !menuLateral.inert) {
      cambiarEstadoMenu(false);
    }
  });
})();
