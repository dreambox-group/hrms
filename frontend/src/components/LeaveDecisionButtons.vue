<template>
	<div v-bind="$attrs" :class="['flex flex-row gap-2', fullWidth ? 'w-full' : 'justify-end']">
		<button
			type="button"
			:class="[
				'flex min-h-[40px] items-center justify-center gap-1.5 rounded-full border border-line bg-white px-4 text-sm font-semibold text-[#B63546] hover:bg-red-50 disabled:opacity-60',
				fullWidth ? 'min-h-[44px] flex-1' : '',
			]"
			:disabled="resource.loading"
			@click.stop="openReject"
		>
			<FeatherIcon name="x" class="h-4 w-4" />
			{{ __("Reject") }}
		</button>
		<button
			type="button"
			:class="[
				'flex min-h-[40px] items-center justify-center gap-1.5 rounded-full bg-brand-600 px-[18px] text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60',
				fullWidth ? 'min-h-[44px] flex-1' : '',
			]"
			:disabled="resource.loading"
			@click.stop="decide('Approved')"
		>
			<FeatherIcon name="check" class="h-4 w-4" />
			{{ __("Approve") }}
		</button>
	</div>

	<!-- a rejection needs a reason, which the employee sees (the owner's decision, 7 Dec 2026) -->
	<ion-modal
		:is-open="rejectOpen"
		:class="isDesktop ? 'centered-dialog' : ''"
		:initial-breakpoint="isDesktop ? undefined : 1"
		:breakpoints="isDesktop ? undefined : [0, 1]"
		@didDismiss="rejectOpen = false"
	>
		<form class="flex w-full flex-col gap-4 bg-white p-5" @submit.prevent="confirmReject" @click.stop>
			<div class="flex flex-row items-center justify-between">
				<h2 class="text-xl font-bold text-ink">{{ rejectTitle }}</h2>
				<button
					type="button"
					class="flex h-10 w-10 items-center justify-center rounded-xl bg-gray-100 text-ink"
					:aria-label="__('Close')"
					@click="rejectOpen = false"
				>
					<FeatherIcon name="x" class="h-5 w-5" />
				</button>
			</div>
			<div class="flex flex-col gap-1.5">
				<label for="reject-reason" class="text-sm font-semibold">{{ __("Reason") }}</label>
				<textarea
					id="reject-reason"
					ref="reasonInput"
					v-model="reason"
					rows="3"
					maxlength="500"
					required
					:placeholder="__('e.g. the team is short that week')"
					class="rounded border border-control bg-white px-3.5 py-2.5 text-[15px] text-ink focus:border-brand-600 focus:ring-brand-600"
				></textarea>
				<p class="text-sm text-gray-600">{{ __("The employee will see this reason.") }}</p>
			</div>
			<div class="flex flex-row gap-2">
				<button
					type="button"
					class="flex min-h-[48px] flex-1 items-center justify-center rounded-full border border-line bg-white text-base font-semibold text-ink hover:bg-gray-50"
					@click="rejectOpen = false"
				>
					{{ __("Cancel") }}
				</button>
				<button
					type="submit"
					class="flex min-h-[48px] flex-1 items-center justify-center gap-1.5 rounded-full bg-[#B63546] text-base font-semibold text-white hover:bg-[#9C2C3C] disabled:bg-gray-300 disabled:text-gray-600"
					:disabled="!reason.trim() || resource.loading"
				>
					<FeatherIcon name="x" class="h-4 w-4" />
					{{ resource.loading ? __("Rejecting…") : __("Reject") }}
				</button>
			</div>
		</form>
	</ion-modal>
</template>

<script setup>
import { computed, inject, nextTick, ref } from "vue"
import { IonModal } from "@ionic/vue"
import { FeatherIcon, toast } from "frappe-ui"

import { useIsDesktop } from "@/composables/useIsDesktop"

import { cutiPenggantiDecision, homeData, leaveDecision, outsideOfficeDecision } from "@/data/home"
import { myLeaves, teamLeaves } from "@/data/leaves"

// the parent's class goes on the buttons, not on the Reject dialog beside them
defineOptions({ inheritAttrs: false })
const __ = inject("$translate")
// a leave request, a Cuti Pengganti request (a day worked, for a day off), or a check-in outside the
// office (an Attendance Request Drea HR made from it)
const props = defineProps({
	leaveApplication: { type: String, default: "" },
	cutiPengganti: { type: String, default: "" },
	attendanceRequest: { type: String, default: "" },
	// an outside-office check-in that was already after the late mark: accepting leaves it late
	late: { type: Boolean, default: false },
	fullWidth: { type: Boolean, default: false },
})
const emit = defineEmits(["decided"])
const resource = computed(() =>
	props.attendanceRequest ? outsideOfficeDecision : props.cutiPengganti ? cutiPenggantiDecision : leaveDecision
)

const isDesktop = useIsDesktop()
const rejectOpen = ref(false)
const reason = ref("")
const reasonInput = ref(null)
const rejectTitle = computed(() =>
	props.attendanceRequest
		? __("Decline this check-in?")
		: props.cutiPengganti
			? __("Reject this overtime submission?")
			: __("Reject this leave request?")
)

function openReject() {
	reason.value = ""
	rejectOpen.value = true
	nextTick(() => setTimeout(() => reasonInput.value?.focus(), 300))
}

function confirmReject() {
	if (!reason.value.trim()) return
	decide("Rejected", reason.value.trim())
}

function doneText(status) {
	if (status === "Open") return __("Your decision was saved. The request is still waiting for other approvers.")
	if (props.attendanceRequest)
		return status === "Approved"
			? props.late
				? __("Accepted: the day counts as present, and still late (checked in after the late mark).")
				: __("Accepted: the day counts as present, on time.")
			: __("Declined: the day counts as late.")
	if (props.cutiPengganti) return __("The overtime submission is now {0}.", [__(status)])
	return __("The leave request is now {0}.", [__(status)])
}

function decide(decision, reasonText = null) {
	resource.value.submit(
		props.attendanceRequest || props.cutiPengganti
			? { name: props.attendanceRequest || props.cutiPengganti, decision, reason: reasonText }
			: { leave_application: props.leaveApplication, decision, reason: reasonText },
		{
			onSuccess(status) {
				rejectOpen.value = false
				toast({
					title: __("Done"),
					text: doneText(status),
					icon: "check-circle",
					position: "bottom-center",
					iconClasses: "text-green-500",
				})
				homeData.reload()
				teamLeaves.reload()
				myLeaves.reload()
				emit("decided", status)
			},
			onError(error) {
				toast({
					title: __("Error"),
					text: error.messages?.[0] || __("Your decision could not be saved."),
					icon: "alert-circle",
					position: "bottom-center",
					iconClasses: "text-red-500",
				})
			},
		}
	)
}
</script>
