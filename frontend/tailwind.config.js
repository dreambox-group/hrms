import frappeUIPreset from "frappe-ui/src/tailwind/preset"
export default {
	presets: [frappeUIPreset],
	content: [
		"./index.html",
		"./src/**/*.{vue,js,ts,jsx,tsx}",
		"./node_modules/frappe-ui/src/components/**/*.{vue,js,ts,jsx,tsx}",
		"../node_modules/frappe-ui/src/components/**/*.{vue,js,ts,jsx,tsx}",
	],
	theme: {
		extend: {
			// Drea Design System v0.10 (Vibe base; colours 3 Dec 2026): one blue for actions, grey for the rest.
			// "brand" is the action blue; the class names stay so screens keep working.
			colors: {
				brand: {
					50: "#F0F7FF", // highlight: selected row, info box
					100: "#CCE5FF", // selected
					300: "#AED4FC", // info border
					600: "#0073EA", // primary: main button, selected tab, focus ring
					700: "#0060B9", // primary hover, link
					800: "#004C94", // text on light blue
				},
				// frappe-ui's greys → Vibe neutrals, step for step by value (owner, 1 Dec 2026), the same
				// way Drea Finance re-points Tailwind's greys: grey text, lines and fills match it
				gray: {
					50: "#F6F7FB", // page
					100: "#ECEDF5", // hover, quiet fill
					200: "#E4E6EF", // row lines
					300: "#D0D4E4", // lines around cards and tables
					400: "#8A8DA0", // lines around inputs and buttons (border-control, 3:1)
					500: "#6E7083", // faint text: placeholders, "—", small notes (text-3, 4.5:1)
					600: "#6E7083", // faint text (was #737486, under 4.5:1 on the grey page)
					700: "#676879", // secondary text, hints
					800: "#323338", // main text
					900: "#1F2024", // strongest text
				},
				ink: "#323338", // main text
				page: "#F6F7FB", // page background
				line: "#D0D4E4", // lines around cards and tables
				control: "#8A8DA0", // lines around inputs and buttons (border-control)
				focus: "#0073EA", // the focus ring, solid
			},
			// corners (Drea Design System, "Shape"): round = you can click it; cards, notices and menus
			// 12 px; input boxes 8 px (rounded); dialogs 20 px (main.css). frappe-ui made xl 16 px and
			// 2xl 20 px, which every card here used.
			borderRadius: {
				xl: "12px",
				"2xl": "12px",
			},
			fontFamily: {
				sans: ["Figtree", "Roboto", "Segoe UI", "system-ui", "sans-serif"],
				title: ["Poppins", "Figtree", "Segoe UI", "system-ui", "sans-serif"],
			},
			screens: {
				standalone: {
					raw: "(display-mode: standalone)",
				},
			},
			padding: {
				"safe-top": "env(safe-area-inset-top)",
				"safe-right": "env(safe-area-inset-right)",
				"safe-bottom": "env(safe-area-inset-bottom)",
				"safe-left": "env(safe-area-inset-left)",
			},
		},
	},
	plugins: [],
}
