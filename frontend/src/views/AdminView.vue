<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const cuentas = ref([]);
const cargando = ref(false);
const procesando = ref(null);
const mensaje = ref("");
const error = ref("");

async function cargar() {
  cargando.value = true;
  error.value = "";
  try {
    const respuesta = await api("/admin/pendientes");
    cuentas.value = respuesta.cuentas;
  } catch (e) {
    error.value = e.message;
  } finally {
    cargando.value = false;
  }
}

async function decidir(id, decision) {
  procesando.value = id;
  mensaje.value = "";
  error.value = "";
  try {
    const respuesta = await api(`/admin/cuentas/${id}/decision`, {
      metodo: "POST",
      cuerpo: { decision },
    });
    mensaje.value = respuesta.mensaje + (respuesta.correo_enviado ? " Correo enviado." : " Aviso: correo no enviado.");
    await cargar();
  } catch (e) {
    error.value = e.message;
  } finally {
    procesando.value = null;
  }
}

onMounted(cargar);
</script>

<template>
  <section>
    <h1 class="h3 mb-3">Administración de cuentas</h1>
    <p class="text-secondary">Solicitudes pendientes de desarrolladores y empresas.</p>
    <button class="btn btn-outline-secondary btn-sm mb-3" @click="cargar" :disabled="cargando">Actualizar</button>
    <div v-if="mensaje" class="alert alert-success" role="status">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div>
    <p v-if="cargando">Cargando solicitudes...</p>
    <p v-else-if="cuentas.length === 0" class="text-secondary">No hay solicitudes pendientes.</p>
    <div v-else class="table-responsive">
      <table class="table table-striped align-middle">
        <thead><tr><th>Nombre</th><th>Correo</th><th>Rol</th><th>Acciones</th></tr></thead>
        <tbody>
          <tr v-for="cuenta in cuentas" :key="cuenta.id">
            <td>{{ cuenta.nombre }}</td>
            <td>{{ cuenta.email }}</td>
            <td>{{ cuenta.rol }}</td>
            <td>
              <button class="btn btn-success btn-sm me-2" :disabled="procesando !== null" @click="decidir(cuenta.id, 'aprobar')">Aprobar</button>
              <button class="btn btn-outline-danger btn-sm" :disabled="procesando !== null" @click="decidir(cuenta.id, 'rechazar')">Rechazar</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
