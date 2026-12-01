<template>
	<ion-page>
		<!--
			Drea Finance's frame (Drea Design System, "The app frame"; owner, 1 Dec 2026): a white 56 px
			bar with the Dreambox mark and the tool's name on the left and the person on the right, and
			on a computer a white 240 px menu on the left with the chosen row in light blue. On a phone
			the sections stay in the bottom tabs (BottomTabs): the owner's choice on 1 Dec 2026, an
			exception to the guide's "menu behind a button on phones", because staff open Drea One on
			their phones every day to check in.
		-->
		<ion-header class="ion-no-border">
			<div class="flex h-14 w-full flex-row items-center gap-3 border-b border-line bg-white px-4">
				<router-link
					:to="{ name: 'Home' }"
					class="font-title flex flex-row items-center gap-2 text-lg font-semibold tracking-tight text-ink"
				>
					<DreaLogo class="h-7 w-7" />
					<span>{{ __("Drea One") }}</span>
				</router-link>
				<div class="ml-auto flex flex-row items-center gap-1 lg:gap-2">
					<!-- the tutorial of this screen (utils/tours.js) -->
					<button
						v-if="tourHere"
						type="button"
						data-tour="help"
						:aria-label="__('Tutorial')"
						:title="__('Tutorial')"
						class="flex h-9 w-9 items-center justify-center rounded-full text-gray-500 hover:bg-gray-100 hover:text-ink"
						@click="startTour(route.name, __)"
					>
						<FeatherIcon name="help-circle" class="h-5 w-5" />
					</button>
					<span data-tour="bell" class="flex items-center"><NotificationBell /></span>
					<router-link
						data-tour="profile"
						:to="{ name: 'Profile' }"
						:aria-label="__('Profile')"
						class="flex flex-row items-center gap-2 rounded-full p-0.5 hover:bg-gray-100 lg:pr-3"
					>
						<span
							class="flex h-8 w-8 flex-none items-center justify-center overflow-hidden rounded-full bg-brand-600 text-[13px] font-semibold text-white"
						>
							<img v-if="user.data?.user_image" :src="user.data.user_image" alt="" class="h-full w-full object-cover" />
							<span v-else aria-hidden="true">{{ initials }}</span>
						</span>
						<span class="hidden text-sm font-medium text-ink lg:inline">{{ user.data?.full_name }}</span>
					</router-link>
				</div>
			</div>
		</ion-header>

		<div class="flex min-h-0 flex-1 flex-row">
			<!-- computers: the menu on the left (phones: the bottom tabs) -->
			<aside class="hidden w-60 flex-none border-r border-line bg-white lg:block">
				<nav data-tour="nav" class="flex h-full flex-col gap-4 overflow-y-auto p-4" :aria-label="__('Main')">
					<ul class="flex flex-col gap-1">
						<li v-for="item in sections" :key="item.route">
							<router-link
								:to="item.route"
								:aria-current="isActive(item) ? 'page' : undefined"
								:class="[
									'flex flex-row items-center gap-2 rounded-sm px-2 py-1.5 text-sm',
									isActive(item)
										? 'bg-brand-100 font-medium text-ink'
										: 'text-ink hover:bg-gray-100',
								]"
							>
								<component :is="item.icon" class="h-4 w-4 flex-none" />
								<span class="flex-1 truncate">{{ item.title }}</span>
							</router-link>
						</li>
					</ul>
					<ul class="mt-auto flex flex-col gap-1 border-t border-line pt-3">
						<li>
							<router-link
								:to="{ name: 'Profile' }"
								:class="[
									'flex flex-row items-center gap-2 rounded-sm px-2 py-1.5 text-sm',
									route.name === 'Profile'
										? 'bg-brand-100 font-medium text-ink'
										: 'text-ink hover:bg-gray-100',
								]"
							>
								<FeatherIcon name="user" class="h-4 w-4 flex-none" />
								<span class="flex-1 truncate">{{ __("My profile") }}</span>
							</router-link>
						</li>
					</ul>
				</nav>
			</aside>

			<ion-content class="ion-no-padding drea-page">
				<div class="mx-auto flex w-full max-w-[1200px] flex-col">
					<div v-if="props.pageTitle || props.backTo" class="flex flex-col gap-2 px-4 pt-6 lg:px-6">
						<router-link
							v-if="props.backTo"
							:to="props.backTo"
							class="flex flex-row items-center gap-1 self-start text-[13px] text-gray-500 hover:text-ink"
						>
							<FeatherIcon name="arrow-left" class="h-3 w-3" />
							{{ props.backLabel || __("Back") }}
						</router-link>
						<div class="flex flex-row flex-wrap items-center justify-between gap-3">
							<h1 v-if="props.pageTitle" class="text-2xl font-semibold text-ink">
								{{ props.pageTitle }}
							</h1>
							<slot name="actions"></slot>
						</div>
					</div>
					<slot name="body"></slot>
				</div>
			</ion-content>
		</div>
	</ion-page>
</template>

<script setup>
import { IonHeader, IonContent, IonPage } from "@ionic/vue"
import { FeatherIcon } from "frappe-ui"
import { useRoute } from "vue-router"
import { computed, inject } from "vue"

import DreaLogo from "@/components/icons/DreaLogo.vue"
import NotificationBell from "@/components/NotificationBell.vue"
import { useMainSections } from "@/utils/navigation"
import { hasTour, startTour } from "@/utils/tours"

const user = inject("$user")
const __ = inject("$translate")
const route = useRoute()
const sections = useMainSections(__)
const tourHere = computed(() => hasTour(route.name))

// the avatar: a photo, or initials on blue (Drea Design System, "Avatar")
const initials = computed(() => {
	const parts = (user.data?.full_name || user.data?.first_name || "").trim().split(/\s+/).filter(Boolean)
	if (!parts.length) return "?"
	return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase()
})

const props = defineProps({
	// shown as the page's heading, under the bar; the bar always says Drea One
	pageTitle: {
		type: String,
		required: false,
		default: "",
	},
	backTo: {
		type: [String, Object],
		required: false,
		default: null,
	},
	backLabel: {
		type: String,
		required: false,
		default: "",
	},
	// kept for older callers: every page now uses the same width
	wide: {
		type: Boolean,
		default: false,
	},
})

function isActive(item) {
	if (item.route === "/home") return route.path === "/home" || route.path === "/approvals"
	if (item.route === "/dashboard/leaves")
		return route.path.startsWith(item.route) || route.path.startsWith("/leave-applications")
	if (item.route === "/dashboard/attendance")
		return route.path.startsWith(item.route) || route.path.startsWith("/employee-checkins")
	return route.path.startsWith(item.route)
}
</script>
