<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";

const saldoUsd = ref("0.00");
const transferencias = ref([]);
const movimientos = ref([]);
const destinoEmail = ref("");
const montoUsd = ref("5.00");
const nota = ref("");
const mensaje = ref("");
const error = ref("");
const enviando = ref(false);

async function cargar() {
  error.value = "";
  try {
    const resp = await api("/transferencias");
    saldoUsd.value = resp.saldo_usd;
    transferencias.value = resp.transferencias;
    movimientos.value = resp.movimientos;
    await sesion.refrescar();
  } catch (e) {
    error.value = e.message;
  }
}

async function transferir() {
  mensaje.value = "";
  error.value = "";
  enviando.value = true;
  try {
    const resp = await api("/transferencias", {
      metodo: "POST",
      cuerpo: {
        destino_email: destinoEmail.value,
        monto_usd: montoUsd.value,
        nota: nota.value,
      },
    });
    mensaje.value = `${resp.mensaje} Nuevo saldo: $${resp.transferencia.saldo_restante_usd} USD.`;
    destinoEmail.value = "";
    nota.value = "";
    await cargar();
  } catch (e) {
    error.value = e.message;
  } finally {
    enviando.value = false;
  }
}

onMounted(cargar);
</script>

<template>
  <div class="row g-4">
    <div class="col-lg-5">
      <div class="card shadow-sm border-0">
        <div class="card-body p-4">
          <h1 class="h5 mb-2">Transferir saldo de crédito</h1>
          <p class="small text-secondary mb-3">
            Saldo disponible: <strong class="text-success fs-6">${{ saldoUsd }} USD</strong>
          </p>

          <form @submit.prevent="transferir" class="d-grid gap-3">
            <div>
              <label class="form-label" for="tr-dest">Correo del destinatario activo</label>
              <input id="tr-dest" v-model="destinoEmail" type="email" required class="form-control" placeholder="empresa2@marketplace.test" />
            </div>
            <div>
              <label class="form-label" for="tr-monto">Monto (USD)</label>
              <input id="tr-monto" v-model="montoUsd" type="number" step="0.01" min="0.01" required class="form-control" />
            </div>
            <div>
              <label class="form-label" for="tr-nota">Nota (opcional)</label>
              <input id="tr-nota" v-model="nota" maxlength="255" class="form-control" placeholder="Ej. Presupuesto de pruebas" />
            </div>

            <div v-if="mensaje" class="alert alert-success py-2 mb-0">{{ mensaje }}</div>
            <div v-if="error" class="alert alert-danger py-2 mb-0">{{ error }}</div>

            <button class="btn btn-dark" :disabled="enviando">
              {{ enviando ? "Transfiriendo..." : "Enviar transferencia" }}
            </button>
          </form>
        </div>
      </div>
    </div>

    <div class="col-lg-7">
      <h2 class="h5 mb-3">Transferencias realizadas y recibidas</h2>
      <div v-if="!transferencias.length" class="alert alert-light border small">Sin transferencias registradas.</div>
      <div v-else class="table-responsive bg-white rounded shadow-sm mb-4">
        <table class="table table-sm align-middle mb-0 small">
          <thead class="table-light">
            <tr>
              <th>Fecha</th>
              <th>Tipo</th>
              <th>Contraparte</th>
              <th>Monto</th>
              <th>Nota</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="t in transferencias" :key="t.id">
              <td class="text-nowrap">{{ (t.creado_en || "").replace("T", " ").slice(0, 19) }}</td>
              <td>
                <span class="badge" :class="t.direccion === 'enviada' ? 'text-bg-warning' : 'text-bg-success'">
                  {{ t.direccion }}
                </span>
              </td>
              <td>{{ t.contraparte_nombre }} ({{ t.contraparte_email }})</td>
              <td class="fw-semibold">${{ t.monto_usd }}</td>
              <td>{{ t.nota }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h2 class="h5 mb-3">Movimientos de saldo (libro contable)</h2>
      <div v-if="!movimientos.length" class="alert alert-light border small">Sin movimientos registrados.</div>
      <div v-else class="table-responsive bg-white rounded shadow-sm">
        <table class="table table-sm align-middle mb-0 small">
          <thead class="table-light">
            <tr>
              <th>Fecha</th>
              <th>Tipo</th>
              <th>Descripción</th>
              <th>Monto</th>
              <th>Saldo final</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in movimientos" :key="m.id">
              <td class="text-nowrap">{{ (m.creado_en || "").replace("T", " ").slice(0, 19) }}</td>
              <td><code>{{ m.tipo }}</code></td>
              <td>{{ m.descripcion }}</td>
              <td :class="Number(m.monto_usd) >= 0 ? 'text-success fw-semibold' : 'text-danger fw-semibold'">
                {{ Number(m.monto_usd) >= 0 ? "+" : "" }}${{ m.monto_usd }}
              </td>
              <td>${{ m.saldo_resultante_usd }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
