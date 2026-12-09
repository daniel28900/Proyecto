function limpiarCamposValidados() {
  // Corrijo los valores guardados por el navegador al volver a abrir un formulario.
  document.querySelectorAll("[data-no-numeros]").forEach((campo) => {
    campo.value = campo.value.replace(/[0-9]/g, "");
  });

  document.querySelectorAll("[data-solo-digitos]").forEach((campo) => {
    campo.value = campo.value.replace(/\D/g, "").slice(0, 15);
  });
}

// Filtro los caracteres inválidos mientras la persona escribe.
document.addEventListener("input", (evento) => {
  const campo = evento.target;
  if (!(campo instanceof HTMLInputElement)) {
    return;
  }

  if (campo.hasAttribute("data-no-numeros")) {
    campo.value = campo.value.replace(/[0-9]/g, "");
  }

  if (campo.hasAttribute("data-solo-digitos")) {
    campo.value = campo.value.replace(/\D/g, "").slice(0, 15);
  }
});

limpiarCamposValidados();
