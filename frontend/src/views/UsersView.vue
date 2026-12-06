<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { user, loadAuthSettings, setAuthEnabled, loadUsers, addUser, updateUser, deleteUser } from '../store'

const isAdmin = computed(() => user.value?.role === 'admin')
const authEnabled = ref(true)
const users = ref<any[]>([])
const newUser = ref({ username: '', password: '', role: 'user' })
const resetPw = ref<Record<string, string>>({})
const msg = ref('')
const err = ref('')

async function reload() {
  if (!isAdmin.value) return
  try {
    authEnabled.value = (await loadAuthSettings()).enabled
    users.value = await loadUsers()
  } catch (e: any) { err.value = e.message }
}

async function toggleAuth() {
  err.value = ''
  try {
    await setAuthEnabled(authEnabled.value)
    msg.value = `Authentication ${authEnabled.value ? 'enabled' : 'disabled'}.`
  } catch (e: any) { err.value = e.message }
}

async function doAddUser() {
  err.value = ''
  try {
    await addUser(newUser.value.username, newUser.value.password, newUser.value.role)
    newUser.value = { username: '', password: '', role: 'user' }
    await reload()
  } catch (e: any) { err.value = e.message }
}

async function doRole(u: any) {
  try { await updateUser(u.username, { role: u.role }); await reload() } catch (e: any) { err.value = e.message }
}
async function doEnabled(u: any) {
  try { await updateUser(u.username, { enabled: u.enabled }); await reload() } catch (e: any) { err.value = e.message }
}
async function doResetPw(u: any) {
  const pw = resetPw.value[u.username]
  if (!pw) return
  try {
    await updateUser(u.username, { password: pw })
    resetPw.value[u.username] = ''
    msg.value = `Password reset for ${u.username}.`
  } catch (e: any) { err.value = e.message }
}
async function doDelete(u: any) {
  if (!confirm(`Delete user '${u.username}'?`)) return
  try { await deleteUser(u.username); await reload() } catch (e: any) { err.value = e.message }
}

onMounted(reload)
</script>

<template>
  <div class="panel" v-if="isAdmin">
    <h2>Users</h2>
    <div class="row" style="margin-bottom: 12px">
      <label><input type="checkbox" v-model="authEnabled" @change="toggleAuth" /> require login</label>
      <span class="muted" v-if="authEnabled">default account admin / admin — change it from the ☰ menu</span>
      <span class="muted" v-if="msg">{{ msg }}</span>
      <span v-if="err" style="color: var(--danger)">{{ err }}</span>
    </div>
    <table v-if="users.length">
      <tr><th>user</th><th>role</th><th>enabled</th><th>reset password</th><th></th></tr>
      <tr v-for="u in users" :key="u.username">
        <td>{{ u.username }}</td>
        <td>
          <select v-model="u.role" style="width: 100px" @change="doRole(u)">
            <option value="admin">admin</option>
            <option value="user">user</option>
          </select>
        </td>
        <td><input type="checkbox" v-model="u.enabled" @change="doEnabled(u)" /></td>
        <td class="row">
          <input type="password" v-model="resetPw[u.username]" placeholder="new password" style="width: 150px" />
          <button class="btn" @click="doResetPw(u)">set</button>
        </td>
        <td><button class="btn danger" @click="doDelete(u)">✕</button></td>
      </tr>
    </table>
    <div class="row" style="margin-top: 10px">
      <input type="text" v-model="newUser.username" placeholder="new username" style="width: 150px" />
      <input type="password" v-model="newUser.password" placeholder="password (min 8)" style="width: 170px" />
      <select v-model="newUser.role" style="width: 100px">
        <option value="user">user</option>
        <option value="admin">admin</option>
      </select>
      <button class="btn primary" @click="doAddUser">Add user</button>
    </div>
  </div>
  <div class="panel" v-else>
    <p class="muted">Only admins can manage users.</p>
  </div>
</template>
