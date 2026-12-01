<template>
	<ion-page>
		<ion-content class="drea-page">
			<div
				v-if="resetPassword.showDialog"
				class="flex h-screen w-screen flex-col bg-white"
			>
				<header class="flex items-center justify-between px-6 py-4">
					<div class="text-lg font-semibold text-gray-900">
						{{ __("Reset Password") }}
					</div>
					<button
						type="button"
						class="text-sm text-gray-600 hover:text-gray-900 underline"
						@click="resetPassword.showDialog = false"
					>
						{{ __("Back to Login") }}
					</button>
				</header>
				<div class="flex flex-1 flex-col items-center justify-center px-8 text-center">
					<p class="text-gray-700">
						{{ __("Your password has expired. Please reset your password to continue") }}
					</p>
					<a
						class="mt-6 inline-flex items-center justify-center gap-2 transition-colors focus:outline-none text-white bg-gray-900 hover:bg-gray-800 active:bg-gray-700 focus-visible:ring focus-visible:ring-gray-400 h-9 text-base px-4 rounded"
						:href="resetPassword.link"
						target="_blank"
					>
						{{ __("Go to Reset Password page") }}
					</a>
				</div>
			</div>

			<!-- Drea Finance's sign-in (owner, 1 Dec 2026): grey page, the full logo above one white card -->
			<div v-else class="flex min-h-full w-full flex-col items-center bg-gray-50 px-4 py-10">
				<div class="flex w-full max-w-sm flex-1 flex-col justify-center">
					<div class="mb-8 flex justify-center">
						<img :src="WORDMARK" alt="Dreambox" class="h-8 w-auto" />
					</div>
					<div class="flex flex-col gap-4 rounded-[20px] border border-line bg-white p-6 shadow-sm sm:p-8">
						<div class="flex flex-col gap-1">
							<h1 class="font-title text-[28px] font-semibold leading-9 text-ink">
								{{ __("Sign in to Drea One") }}
							</h1>
							<p class="text-sm text-gray-700">{{ __("For Dreambox staff.") }}</p>
						</div>
						<form v-if="!user_pass_login_disabled.data" class="drea-signin flex flex-col gap-4" @submit.prevent="submit">
							<Input
								:label="__('Email')"
								v-model="email"
								type="text"
								autocomplete="username"
							/>
							<div class="flex flex-col gap-1.5">
								<Input
									:label="__('Password')"
									type="password"
									v-model="password"
									autocomplete="current-password"
								/>
								<router-link
									:to="{ name: 'ForgotPassword', query: email ? { email } : {} }"
									class="self-end text-sm text-brand-700 hover:underline"
								>
									{{ __("Forgot your password?") }}
								</router-link>
							</div>
							<ErrorMessage :message="errorMessage" />
							<Button
								:loading="session.login.loading"
								variant="solid"
								class="!mt-2 !h-10 !rounded-full !bg-brand-600 !text-white hover:!bg-brand-700 disabled:opacity-60"
							>
								{{ __("Sign in") }}
							</Button>
						</form>

						<template v-if="authProviders.data?.length">
							<div v-if="!user_pass_login_disabled.data" class="text-center text-sm text-gray-700">{{ __("or") }}</div>
							<div class="flex flex-col gap-3">
								<a
									v-for="provider in authProviders.data"
									:key="provider.name"
									class="flex h-10 items-center justify-center gap-2 rounded-full border border-[#C3C6D4] bg-white text-sm font-medium text-ink hover:bg-gray-100"
									:href="provider.auth_url"
								>
									<img class="h-4 w-4" :src="provider.icon" :alt="provider.provider_name" />
									<span>{{ __("Sign in with {0}", [provider.provider_name]) }}</span>
								</a>
							</div>
						</template>

						<div v-else-if="user_pass_login_disabled.data" class="py-4 text-center text-gray-700">
							{{ __("You cannot sign in here yet. Please ask HR.") }}
						</div>
					</div>
				</div>
				<footer class="mt-10 text-center text-xs leading-relaxed text-gray-700">
					<p>© {{ new Date().getFullYear() }} Dreambox. All rights reserved.</p>
					<p>Summarecon Scientia Square Park, Gading Serpong, Tangerang, Banten 15810</p>
					<p><a href="https://www.dreamboxgroup.com" target="_blank" rel="noreferrer" class="hover:underline">dreamboxgroup.com</a></p>
				</footer>
			</div>
			<Dialog v-model="otp.showDialog">
				<template #body-title>
					<h2 class="text-lg font-bold">{{ __("OTP Verification") }}</h2>
				</template>
				<template #body-content>
					<p class="mb-4" v-if="otp.verification.prompt">
						{{ otp.verification.prompt }}
					</p>

					<form class="flex flex-col space-y-4" @submit.prevent="submit">
						<Input
							:label="__('OTP Code')"
							type="text"
							placeholder="000000"
							v-model="otp.code"
							autocomplete="one-time-code"
						/>
						<ErrorMessage :message="errorMessage" />
						<Button
							:loading="session.otp.loading"
							variant="solid"
							class="disabled:bg-gray-700 disabled:text-white !mt-6"
						>
							{{ __("Verify") }}
						</Button>
					</form>
				</template>
			</Dialog>
		</ion-content>
	</ion-page>
</template>

<script setup>
// the full Dreambox logo, served by the hrms app (not bundled), as DreaLogo does with the mark
const WORDMARK = "/assets/hrms/images/dreambox-wordmark.png"

import { IonPage, IonContent } from "@ionic/vue"
import { inject, reactive, ref } from "vue"
import { Input, Button, ErrorMessage, Dialog, createResource } from "frappe-ui"


const email = ref(null)
const password = ref(null)
const errorMessage = ref("")

const resetPassword = reactive({
	showDialog: false,
	link: "",
})
const otp = reactive({
	showDialog: false,
	tmp_id: "",
	code: "",
	verification: {},
})

const session = inject("$session")
const __ = inject("$translate")

async function submit(e) {
	try {
		let response
		if (otp.showDialog) {
			response = await session.otp(otp.tmp_id, otp.code)
		} else {
			response = await session.login(email.value, password.value)
		}

		if (response.message === "Password Reset") {
			resetPassword.showDialog = true
			resetPassword.link = response.redirect_to
		} else {
			resetPassword.showDialog = false
			resetPassword.link = ""
		}

		// OTP verification
		if (response.verification) {
			if (response.verification.setup) {
				otp.showDialog = true
				otp.tmp_id = response.tmp_id
				otp.verification = response.verification
			} else {
				// Don't bother handling impossible OTP setup (e.g. no phone number).
				window.open("/login?redirect-to=" + encodeURIComponent(window.location.pathname), "_blank")
			}
		}
	} catch (error) {
		errorMessage.value = error.messages.join("\n")
	}
}

const user_pass_login_disabled = createResource({
	url: "hrms.api.system_settings.get_user_pass_login_disabled",
	method: 'GET',
	initialData: 1,
	auto: true,
})

const authProviders = createResource({
	url: "hrms.api.oauth.oauth_providers",
	auto: true,
})
</script>
