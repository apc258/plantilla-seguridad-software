// Cliente mínimo para el backend. Todas las rutas son relativas (/api/...).

export class ErrorApi extends Error {
  constructor(mensaje, estado) {
    super(mensaje);
    this.estado = estado;
  }
}

export async function api(ruta, { metodo = "GET", cuerpo } = {}) {
  const opciones = {
    method: metodo,
    credentials: "include",
    headers: { Accept: "application/json" },
  };
  if (metodo !== "GET") {
    opciones.headers["Content-Type"] = "application/json";
    opciones.body = JSON.stringify(cuerpo ?? {});
    try {
      const usuario = JSON.parse(localStorage.getItem("usuario"));
      if (usuario?.csrf_token) opciones.headers["X-CSRF-Token"] = usuario.csrf_token;
    } catch {
      // El usuario aun no ha iniciado sesion.
    }
  }
  const respuesta = await fetch(`/api${ruta}`, opciones);
  const datos = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    throw new ErrorApi(datos.error || `Error ${respuesta.status}`, respuesta.status);
  }
  return datos;
}
