<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";

const cuenta = ref(null);
const nombre = ref("");
const mensaje = ref("");
const resultado = ref(null);
const error = ref("");
const claveVisible = ref("");
const creandoClave = ref(false);
const mensajeClave = ref("");

// Datos del programa de referidos.
const datosReferidos = ref(null);
const cargandoReferidos = ref(false);
const errorReferidos = ref("");
const mensajeCopiado = ref("");

let urlApiExterna = "";
let caso = "";

onMounted(async () => {
  try {
    cuenta.value = (await api(`/cuentas/${sesion.usuario.id}`)).cuenta;
    nombre.value = cuenta.value.nombre;
  } catch (e) {
    error.value = e.message;
    return;
  }

  try {
    const config = await api("/config");
    urlApiExterna = config.api_externa;
    caso = config.caso;
  } catch (e) {
    error.value = e.message;
  }

  // Consultar referidos solamente para desarrolladores y empresas.
  if (["desarrollador", "empresa"].includes(cuenta.value.rol)) {
    await cargarReferidos();
  }
});

async function guardarPerfil() {
  mensaje.value = "";
  error.value = "";

  try {
    cuenta.value = (
      await api(`/cuentas/${sesion.usuario.id}`, {
        metodo: "PUT",
        cuerpo: { nombre: nombre.value },
      })
    ).cuenta;

    sesion.iniciar({
      ...sesion.usuario,
      nombre: cuenta.value.nombre,
    });

    mensaje.value = "Perfil actualizado.";
  } catch (e) {
    error.value = e.message;
  }
}

async function emitirClave() {
  creandoClave.value = true;
  mensajeClave.value = "";
  claveVisible.value = "";
  error.value = "";

  try {
    const respuesta = await api("/auth/api-key", {
      metodo: "POST",
    });

    claveVisible.value = respuesta.api_key;

    mensajeClave.value =
      respuesta.mensaje +
      (respuesta.correo_enviado
        ? " También enviada a Mailpit."
        : " Correo no enviado.");
  } catch (e) {
    error.value = e.message;
  } finally {
    creandoClave.value = false;
  }
}

// Consultar código, saldo, referidos e historial.
async function cargarReferidos() {
  cargandoReferidos.value = true;
  errorReferidos.value = "";

  try {
    datosReferidos.value = await api("/referidos");
  } catch (e) {
    errorReferidos.value = e.message;
  } finally {
    cargandoReferidos.value = false;
  }
}

// Copiar código personal de invitación.
async function copiarCodigo() {
  const codigo = datosReferidos.value?.codigo_referido;

  if (!codigo) return;

  try {
    await navigator.clipboard.writeText(codigo);
    mensajeCopiado.value = "Código copiado correctamente.";
  } catch (e) {
    mensajeCopiado.value =
      "No fue posible copiar el código. Puedes seleccionarlo manualmente.";
  }
}

// Presentar saldo en dólares.
function formatoDinero(valor) {
  return new Intl.NumberFormat("es-CO", {
    style: "currency",
    currency: "USD",
  }).format(Number(valor || 0));
}

// Presentar fechas.
function formatoFecha(valor) {
  if (!valor) return "Sin fecha";

  const fecha = new Date(valor);

  if (Number.isNaN(fecha.getTime())) {
    return String(valor);
  }

  return fecha.toLocaleString("es-CO");
}

async function probarApiExterna() {
  error.value = "";
  resultado.value = null;

  try {
    const ruta =
      caso === "marketplace"
        ? `/ejemplo/api-externa?url=${encodeURIComponent(
            urlApiExterna + "/models"
          )}`
        : "/ejemplo/api-externa";

    resultado.value = await api(ruta);
  } catch (e) {
    error.value = e.message;
  }
}
</script>

<template>
  <div class="col-lg-8">
    <h1 class="h3">Panel</h1>

    <p v-if="cuenta">
      Bienvenido, <span>{{ cuenta.nombre }}</span>.
      Rol: <strong>{{ cuenta.rol }}</strong>.
    </p>

    <!-- PERFIL -->
    <h2 class="h5 mt-4">Mi perfil</h2>

    <form
      class="d-flex gap-2 mb-3"
      @submit.prevent="guardarPerfil"
    >
      <input
        v-model="nombre"
        class="form-control"
      />
      <button class="btn btn-dark">
        Guardar
      </button>
    </form>

    <div
      v-if="mensaje"
      class="alert alert-success py-2"
    >
      {{ mensaje }}
    </div>

    <!-- API KEY -->
    <div
      v-if="cuenta && ['desarrollador', 'empresa'].includes(cuenta.rol)"
      class="border rounded p-3 my-3"
    >
      <h2 class="h5">Mi API key</h2>

      <p class="small text-secondary mb-2">
        Genera o reemplaza tu clave personal.
        La anterior deja de funcionar.
      </p>

      <button
        class="btn btn-outline-dark btn-sm"
        :disabled="creandoClave"
        @click="emitirClave"
      >
        {{ creandoClave ? "Generando..." : "Generar / reemplazar API key" }}
      </button>

      <div
        v-if="mensajeClave"
        class="alert alert-info mt-3"
        role="status"
      >
        {{ mensajeClave }}
      </div>

      <div v-if="claveVisible" class="mt-2">
        <label class="form-label">
          Clave (solo visible ahora; no compartas capturas)
        </label>

        <input
          class="form-control font-monospace"
          readonly
          :value="claveVisible"
          autocomplete="off"
        />
      </div>
    </div>

    <!-- PROGRAMA DE REFERIDOS -->
    <section
      v-if="cuenta && ['desarrollador', 'empresa'].includes(cuenta.rol)"
      class="border rounded p-3 my-4"
    >
      <div class="d-flex justify-content-between align-items-center flex-wrap gap-2">
        <h2 class="h5 mb-0">
          Mi programa de referidos
        </h2>

        <button
          class="btn btn-outline-secondary btn-sm"
          :disabled="cargandoReferidos"
          @click="cargarReferidos"
        >
          {{ cargandoReferidos ? "Actualizando..." : "Actualizar" }}
        </button>
      </div>

      <p class="text-secondary small mt-2">
        Invita a nuevos desarrolladores o empresas.
        Cuando su cuenta sea aprobada, recibirás una bonificación de 5 USD.
      </p>

      <div
        v-if="errorReferidos"
        class="alert alert-danger py-2"
      >
        {{ errorReferidos }}
      </div>

      <div
        v-if="cargandoReferidos && !datosReferidos"
        class="text-secondary py-3"
      >
        Consultando tus referidos...
      </div>

      <div v-if="datosReferidos">
        <!-- SALDO Y TOTAL -->
        <div class="row g-3 my-2">
          <div class="col-md-6">
            <div class="bg-light border rounded p-3 h-100">
              <div class="small text-secondary">
                Saldo acumulado
              </div>

              <div class="fs-3 fw-bold text-success">
                {{ formatoDinero(datosReferidos.saldo) }}
              </div>
            </div>
          </div>

          <div class="col-md-6">
            <div class="bg-light border rounded p-3 h-100">
              <div class="small text-secondary">
                Usuarios invitados
              </div>

              <div class="fs-3 fw-bold">
                {{ datosReferidos.total_referidos }}
              </div>
            </div>
          </div>
        </div>

        <!-- CODIGO PERSONAL -->
        <div class="mt-3">
          <label class="form-label fw-semibold">
            Mi código de invitación
          </label>

          <div class="input-group">
            <input
              class="form-control font-monospace"
              readonly
              :value="datosReferidos.codigo_referido"
            />

            <button
              class="btn btn-dark"
              type="button"
              @click="copiarCodigo"
            >
              Copiar código
            </button>
          </div>

          <div
            v-if="mensajeCopiado"
            class="small text-success mt-2"
          >
            {{ mensajeCopiado }}
          </div>
        </div>

        <!-- LISTADO DE REFERIDOS -->
        <h3 class="h6 mt-4">
          Usuarios invitados
        </h3>

        <div
          v-if="datosReferidos.referidos.length === 0"
          class="alert alert-light border small"
        >
          Todavía no tienes usuarios invitados.
          Comparte tu código para comenzar.
        </div>

        <div
          v-else
          class="table-responsive"
        >
          <table class="table table-sm table-striped align-middle">
            <thead>
              <tr>
                <th>Nombre</th>
                <th>Estado</th>
                <th>Registro</th>
              </tr>
            </thead>

            <tbody>
              <tr
                v-for="usuario in datosReferidos.referidos"
                :key="usuario.id"
              >
                <td>{{ usuario.nombre }}</td>

                <td>
                  <span
                    class="badge"
                    :class="
                      usuario.estado === 'activo'
                        ? 'text-bg-success'
                        : usuario.estado === 'pendiente'
                          ? 'text-bg-warning'
                          : 'text-bg-secondary'
                    "
                  >
                    {{ usuario.estado }}
                  </span>
                </td>

                <td>
                  {{ formatoFecha(usuario.creado_en) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- HISTORIAL DE CREDITOS -->
        <h3 class="h6 mt-4">
          Historial de créditos
        </h3>

        <div
          v-if="datosReferidos.movimientos.length === 0"
          class="alert alert-light border small"
        >
          Todavía no has recibido bonificaciones.
        </div>

        <div
          v-else
          class="table-responsive"
        >
          <table class="table table-sm table-striped align-middle">
            <thead>
              <tr>
                <th>Descripción</th>
                <th>Tipo</th>
                <th>Importe</th>
                <th>Fecha</th>
              </tr>
            </thead>

            <tbody>
              <tr
                v-for="(movimiento, indice) in datosReferidos.movimientos"
                :key="indice"
              >
                <td>{{ movimiento.descripcion }}</td>
                <td>{{ movimiento.tipo }}</td>
                <td class="text-success fw-semibold">
                  {{ formatoDinero(movimiento.monto) }}
                </td>
                <td>
                  {{ formatoFecha(movimiento.creado_en) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- API EXTERNA -->
    <h2 class="h5 mt-4">API externa</h2>

    <button
      class="btn btn-outline-dark btn-sm"
      @click="probarApiExterna"
    >
      Probar la API externa (simulada)
    </button>

    <div
      v-if="error"
      class="alert alert-danger py-2 mt-3"
    >
      {{ error }}
    </div>

    <pre
      v-if="resultado"
      class="bg-light border rounded p-3 mt-3 small"
    >{{ JSON.stringify(resultado, null, 2) }}</pre>
  </div>
</template>
