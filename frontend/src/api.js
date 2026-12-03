// Cliente HTTP para el backend bajo el mismo origen (/api/...).

export class ErrorApi extends Error {
  constructor(mensaje, estado) {
    super(mensaje);
    this.estado = estado;
  }
}

export async function api(ruta, { metodo = "GET", cuerpo, headers = {} } = {}) {
  const opciones = {
    method: metodo,
    credentials: "include",
    headers: { Accept: "application/json", ...headers },
  };
  if (metodo !== "GET" && metodo !== "HEAD") {
    opciones.headers["Content-Type"] = "application/json";
    opciones.body = JSON.stringify(cuerpo ?? {});
  }
  const respuesta = await fetch(`/api${ruta}`, opciones);
  const datos = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    throw new ErrorApi(datos.error || `Error ${respuesta.status}`, respuesta.status);
  }
  return datos;
}
