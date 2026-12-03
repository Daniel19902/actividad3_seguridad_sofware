<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";

const cuenta = ref(null);
const referidos = ref(null);
const nombre = ref("");
const organizacion = ref("");
const descripcion = ref("");
const mensaje = ref("");
const error = ref("");
const nuevaApiKey = ref("");
const regenerando = ref(false);

async function cargarDatos() {
  error.value = "";
  try {
    const resp = await api("/perfil");
    cuenta.value = resp.cuenta;
    sesion.iniciar(resp.cuenta);
    nombre.value = resp.cuenta.nombre;
    organizacion.value = resp.cuenta.organizacion || "";
    descripcion.value = resp.cuenta.descripcion_perfil || "";
    referidos.value = await api("/referidos");
  } catch (e) {
    error.value = e.message;
  }
}

async function guardarPerfil() {
  mensaje.value = "";
  error.value = "";
  try {
    const resp = await api("/perfil", {
      metodo: "PUT",
      cuerpo: {
        nombre: nombre.value,
        organizacion: organizacion.value,
        descripcion_perfil: descripcion.value,
      },
    });
    cuenta.value = resp.cuenta;
    sesion.iniciar(resp.cuenta);
    mensaje.value = "Perfil actualizado correctamente.";
  } catch (e) {
    error.value = e.message;
  }
}

async function regenerarApiKey() {
  error.value = "";
  mensaje.value = "";
  nuevaApiKey.value = "";
  regenerando.value = true;
  try {
    const resp = await api("/perfil/regenerar-api-key", { metodo: "POST" });
    nuevaApiKey.value = resp.api_key;
    cuenta.value.api_key_prefijo = resp.api_key_prefijo;
    mensaje.value = resp.mensaje;
  } catch (e) {
    error.value = e.message;
  } finally {
    regenerando.value = false;
  }
}

onMounted(cargarDatos);
</script>

<template>
  <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
  <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>

  <div v-if="cuenta" class="row g-4">
    <div class="col-lg-7">
      <div class="card shadow-sm border-0 mb-4">
        <div class="card-body p-4">
          <div class="d-flex justify-content-between align-items-center mb-3">
            <h1 class="h4 mb-0">Mi perfil</h1>
            <span class="badge text-bg-dark">{{ cuenta.rol }}</span>
          </div>
          <p class="small text-secondary mb-3">
            Correo: <strong>{{ cuenta.email }}</strong>
            <span v-if="cuenta.rol !== 'admin'"> · Saldo disponible: <strong class="text-success">${{ cuenta.saldo_usd }} USD</strong></span>
          </p>

          <form @submit.prevent="guardarPerfil" class="d-grid gap-3">
            <div>
              <label class="form-label" for="p-nombre">Nombre</label>
              <input id="p-nombre" v-model="nombre" required minlength="2" maxlength="120" class="form-control" />
            </div>
            <div>
              <label class="form-label" for="p-org">Organización</label>
              <input id="p-org" v-model="organizacion" maxlength="120" class="form-control" />
            </div>
            <div>
              <label class="form-label" for="p-desc">Descripción del perfil</label>
              <textarea id="p-desc" v-model="descripcion" rows="3" maxlength="1000" class="form-control"></textarea>
            </div>
            <div>
              <button class="btn btn-dark">Guardar cambios</button>
            </div>
          </form>
        </div>
      </div>

      <div v-if="cuenta.rol !== 'admin'" class="card shadow-sm border-0">
        <div class="card-body p-4">
          <h2 class="h5 mb-2">Credenciales de API (API Key)</h2>
          <p class="small text-secondary">
            Tu API key se almacena únicamente como hash criptográfico en la base de datos.
            Prefijo activo: <code>{{ cuenta.api_key_prefijo || "Sin llave" }}...</code>
          </p>
          <button class="btn btn-outline-dark btn-sm" :disabled="regenerando" @click="regenerarApiKey">
            {{ regenerando ? "Generando..." : "Regenerar API Key" }}
          </button>

          <div v-if="nuevaApiKey" class="alert alert-warning mt-3 mb-0">
            <div class="fw-semibold mb-1">Nueva API Key (cópiala ahora, solo se muestra una vez):</div>
            <code class="user-select-all d-block p-2 bg-white border rounded">{{ nuevaApiKey }}</code>
          </div>
        </div>
      </div>
    </div>

    <div class="col-lg-5" v-if="referidos">
      <div class="card shadow-sm border-0">
        <div class="card-body p-4">
          <h2 class="h5 mb-2">Programa de referidos</h2>
          <p class="small text-secondary">
            Comparte tu código y recibe <strong>${{ referidos.bono_por_referido_usd }} USD</strong>
            cuando el usuario referido sea aprobado.
          </p>
          <div class="p-3 bg-light border rounded text-center mb-3">
            <div class="small text-secondary">Tu código de referido</div>
            <div class="fs-4 fw-bold font-monospace user-select-all">{{ referidos.codigo_referido || "—" }}</div>
          </div>

          <div class="row text-center g-2 mb-3">
            <div class="col-6">
              <div class="border rounded p-2">
                <div class="small text-secondary">Bonificados</div>
                <div class="fw-bold">{{ referidos.referidos_bonificados }} / {{ referidos.total_referidos }}</div>
              </div>
            </div>
            <div class="col-6">
              <div class="border rounded p-2">
                <div class="small text-secondary">Total ganado</div>
                <div class="fw-bold text-success">${{ referidos.total_ganado_usd }} USD</div>
              </div>
            </div>
          </div>

          <h3 class="h6">Historial de referidos</h3>
          <p v-if="!referidos.referidos.length" class="small text-secondary mb-0">
            Aún no tienes usuarios registrados con tu código.
          </p>
          <ul v-else class="list-group list-group-flush small">
            <li
              v-for="r in referidos.referidos"
              :key="r.id"
              class="list-group-item px-0 d-flex justify-content-between align-items-center"
            >
              <div>
                <div class="fw-semibold">{{ r.nombre }}</div>
                <div class="text-secondary">{{ r.email }}</div>
              </div>
              <span class="badge" :class="r.bonificado ? 'text-bg-success' : 'text-bg-secondary'">
                {{ r.bonificado ? "+$5.00 USD" : r.estado }}
              </span>
            </li>
          </ul>
        </div>
      </div>
    </div>
  </div>
</template>
