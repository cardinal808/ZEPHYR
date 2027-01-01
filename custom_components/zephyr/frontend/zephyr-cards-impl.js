// src/format.ts
var e = /* @__PURE__ */ new Map(), t = /* @__PURE__ */ new Map();
function n(e, t) {
	let n = t || "en";
	return n.toLowerCase().startsWith(e) ? n : e === "nl" ? "nl-NL" : "en";
}
function r(t, n = {}) {
	t.toLowerCase().startsWith("nl") && n.hour !== void 0 && n.hour12 === void 0 && n.hourCycle === void 0 && (n = {
		...n,
		hourCycle: "h23"
	});
	let r = `${t}|${JSON.stringify(n)}`, i = e.get(r);
	return i || (i = new Intl.DateTimeFormat(t, n), e.set(r, i)), i;
}
function i(e, n = {}) {
	let r = `${e}|${JSON.stringify(n)}`, i = t.get(r);
	return i || (i = new Intl.NumberFormat(e, n), t.set(r, i)), i;
}
function a(e, t, n) {
	return i(t, {
		minimumFractionDigits: n,
		maximumFractionDigits: n
	}).format(e);
}
function o(e, t) {
	let n = i(t, {
		style: "currency",
		currency: "EUR",
		minimumFractionDigits: 2,
		maximumFractionDigits: 2
	}).format(Math.abs(e));
	return e < 0 ? "−" + n : n;
}
function s(e, t) {
	let n = i(t, {
		style: "currency",
		currency: "EUR",
		minimumFractionDigits: 3,
		maximumFractionDigits: 3
	}).format(Math.abs(e));
	return e < 0 ? "−" + n : n;
}
function c(e, t) {
	return `${a(Math.round(Math.abs(e)), t, 0)} W`;
}
function l(e, t) {
	return (e > 0 ? "+" : e < 0 ? "−" : "") + c(e, t);
}
function u(e, t, n = 1) {
	return `${a(e, t, n)} kWh`;
}
function d(e, t) {
	return `${a(Math.round(e), t, 0)} %`;
}
function f(e, t, n) {
	return r(t, {
		hour: "2-digit",
		minute: "2-digit",
		hour12: !1,
		timeZone: n
	}).format(new Date(e));
}
function p(e, t, n) {
	return r(t, {
		weekday: "short",
		day: "numeric",
		month: "short",
		timeZone: n
	}).format(new Date(e));
}
function m(e, t, n) {
	let i = r("en-CA", {
		year: "numeric",
		month: "2-digit",
		day: "2-digit",
		timeZone: n
	});
	return i.format(new Date(e)) === i.format(new Date(t));
}
// src/define.ts
function h(e) {
	return (t) => (customElements.get(e) || customElements.define(e, t), t);
}
// node_modules/@lit/reactive-element/css-tag.js
var g = globalThis, _ = g.ShadowRoot && (g.ShadyCSS === void 0 || g.ShadyCSS.nativeShadow) && "adoptedStyleSheets" in Document.prototype && "replace" in CSSStyleSheet.prototype, v = Symbol(), ee = /* @__PURE__ */ new WeakMap(), te = class {
	constructor(e, t, n) {
		if (this._$cssResult$ = !0, n !== v) throw Error("CSSResult is not constructable. Use `unsafeCSS` or `css` instead.");
		this.cssText = e, this.t = t;
	}
	get styleSheet() {
		let e = this.o, t = this.t;
		if (_ && e === void 0) {
			let n = t !== void 0 && t.length === 1;
			n && (e = ee.get(t)), e === void 0 && ((this.o = e = new CSSStyleSheet()).replaceSync(this.cssText), n && ee.set(t, e));
		}
		return e;
	}
	toString() {
		return this.cssText;
	}
}, y = (e) => new te(typeof e == "string" ? e : e + "", void 0, v), b = (e, ...t) => new te(e.length === 1 ? e[0] : t.reduce((t, n, r) => t + ((e) => {
	if (!0 === e._$cssResult$) return e.cssText;
	if (typeof e == "number") return e;
	throw Error("Value passed to 'css' function must be a 'css' function result: " + e + ". Use 'unsafeCSS' to pass non-literal values, but take care to ensure page security.");
})(n) + e[r + 1], e[0]), e, v), ne = (e, t) => {
	if (_) e.adoptedStyleSheets = t.map((e) => e instanceof CSSStyleSheet ? e : e.styleSheet);
	else for (let n of t) {
		let t = document.createElement("style"), r = g.litNonce;
		r !== void 0 && t.setAttribute("nonce", r), t.textContent = n.cssText, e.appendChild(t);
	}
}, re = _ ? (e) => e : (e) => e instanceof CSSStyleSheet ? ((e) => {
	let t = "";
	for (let n of e.cssRules) t += n.cssText;
	return y(t);
})(e) : e, { is: ie, defineProperty: ae, getOwnPropertyDescriptor: oe, getOwnPropertyNames: se, getOwnPropertySymbols: ce, getPrototypeOf: le } = Object, ue = globalThis, de = ue.trustedTypes, fe = de ? de.emptyScript : "", pe = ue.reactiveElementPolyfillSupport, me = (e, t) => e, he = {
	toAttribute(e, t) {
		switch (t) {
			case Boolean:
				e = e ? fe : null;
				break;
			case Object:
			case Array: e = e == null ? e : JSON.stringify(e);
		}
		return e;
	},
	fromAttribute(e, t) {
		let n = e;
		switch (t) {
			case Boolean:
				n = e !== null;
				break;
			case Number:
				n = e === null ? null : Number(e);
				break;
			case Object:
			case Array: try {
				n = JSON.parse(e);
			} catch {
				n = null;
			}
		}
		return n;
	}
}, ge = (e, t) => !ie(e, t), _e = {
	attribute: !0,
	type: String,
	converter: he,
	reflect: !1,
	useDefault: !1,
	hasChanged: ge
};
Symbol.metadata ??= Symbol("metadata"), ue.litPropertyMetadata ??= /* @__PURE__ */ new WeakMap();
var x = class extends HTMLElement {
	static addInitializer(e) {
		this._$Ei(), (this.l ??= []).push(e);
	}
	static get observedAttributes() {
		return this.finalize(), this._$Eh && [...this._$Eh.keys()];
	}
	static createProperty(e, t = _e) {
		if (t.state && (t.attribute = !1), this._$Ei(), this.prototype.hasOwnProperty(e) && ((t = Object.create(t)).wrapped = !0), this.elementProperties.set(e, t), !t.noAccessor) {
			let n = Symbol(), r = this.getPropertyDescriptor(e, n, t);
			r !== void 0 && ae(this.prototype, e, r);
		}
	}
	static getPropertyDescriptor(e, t, n) {
		let { get: r, set: i } = oe(this.prototype, e) ?? {
			get() {
				return this[t];
			},
			set(e) {
				this[t] = e;
			}
		};
		return {
			get: r,
			set(t) {
				let a = r?.call(this);
				i?.call(this, t), this.requestUpdate(e, a, n);
			},
			configurable: !0,
			enumerable: !0
		};
	}
	static getPropertyOptions(e) {
		return this.elementProperties.get(e) ?? _e;
	}
	static _$Ei() {
		if (this.hasOwnProperty(me("elementProperties"))) return;
		let e = le(this);
		e.finalize(), e.l !== void 0 && (this.l = [...e.l]), this.elementProperties = new Map(e.elementProperties);
	}
	static finalize() {
		if (this.hasOwnProperty(me("finalized"))) return;
		if (this.finalized = !0, this._$Ei(), this.hasOwnProperty(me("properties"))) {
			let e = this.properties, t = [...se(e), ...ce(e)];
			for (let n of t) this.createProperty(n, e[n]);
		}
		let e = this[Symbol.metadata];
		if (e !== null) {
			let t = litPropertyMetadata.get(e);
			if (t !== void 0) for (let [e, n] of t) this.elementProperties.set(e, n);
		}
		this._$Eh = /* @__PURE__ */ new Map();
		for (let [e, t] of this.elementProperties) {
			let n = this._$Eu(e, t);
			n !== void 0 && this._$Eh.set(n, e);
		}
		this.elementStyles = this.finalizeStyles(this.styles);
	}
	static finalizeStyles(e) {
		let t = [];
		if (Array.isArray(e)) {
			let n = new Set(e.flat(1 / 0).reverse());
			for (let e of n) t.unshift(re(e));
		} else e !== void 0 && t.push(re(e));
		return t;
	}
	static _$Eu(e, t) {
		let n = t.attribute;
		return !1 === n ? void 0 : typeof n == "string" ? n : typeof e == "string" ? e.toLowerCase() : void 0;
	}
	constructor() {
		super(), this._$Ep = void 0, this.isUpdatePending = !1, this.hasUpdated = !1, this._$Em = null, this._$Ev();
	}
	_$Ev() {
		this._$ES = new Promise((e) => this.enableUpdating = e), this._$AL = /* @__PURE__ */ new Map(), this._$E_(), this.requestUpdate(), this.constructor.l?.forEach((e) => e(this));
	}
	addController(e) {
		(this._$EO ??= /* @__PURE__ */ new Set()).add(e), this.renderRoot !== void 0 && this.isConnected && e.hostConnected?.();
	}
	removeController(e) {
		this._$EO?.delete(e);
	}
	_$E_() {
		let e = /* @__PURE__ */ new Map(), t = this.constructor.elementProperties;
		for (let n of t.keys()) this.hasOwnProperty(n) && (e.set(n, this[n]), delete this[n]);
		e.size > 0 && (this._$Ep = e);
	}
	createRenderRoot() {
		let e = this.shadowRoot ?? this.attachShadow(this.constructor.shadowRootOptions);
		return ne(e, this.constructor.elementStyles), e;
	}
	connectedCallback() {
		this.renderRoot ??= this.createRenderRoot(), this.enableUpdating(!0), this._$EO?.forEach((e) => e.hostConnected?.());
	}
	enableUpdating(e) {}
	disconnectedCallback() {
		this._$EO?.forEach((e) => e.hostDisconnected?.());
	}
	attributeChangedCallback(e, t, n) {
		this._$AK(e, n);
	}
	_$ET(e, t) {
		let n = this.constructor.elementProperties.get(e), r = this.constructor._$Eu(e, n);
		if (r !== void 0 && !0 === n.reflect) {
			let i = (n.converter?.toAttribute === void 0 ? he : n.converter).toAttribute(t, n.type);
			this._$Em = e, i == null ? this.removeAttribute(r) : this.setAttribute(r, i), this._$Em = null;
		}
	}
	_$AK(e, t) {
		let n = this.constructor, r = n._$Eh.get(e);
		if (r !== void 0 && this._$Em !== r) {
			let e = n.getPropertyOptions(r), i = typeof e.converter == "function" ? { fromAttribute: e.converter } : e.converter?.fromAttribute === void 0 ? he : e.converter;
			this._$Em = r;
			let a = i.fromAttribute(t, e.type);
			this[r] = a ?? this._$Ej?.get(r) ?? a, this._$Em = null;
		}
	}
	requestUpdate(e, t, n, r = !1, i) {
		if (e !== void 0) {
			let a = this.constructor;
			if (!1 === r && (i = this[e]), n ??= a.getPropertyOptions(e), !((n.hasChanged ?? ge)(i, t) || n.useDefault && n.reflect && i === this._$Ej?.get(e) && !this.hasAttribute(a._$Eu(e, n)))) return;
			this.C(e, t, n);
		}
		!1 === this.isUpdatePending && (this._$ES = this._$EP());
	}
	C(e, t, { useDefault: n, reflect: r, wrapped: i }, a) {
		n && !(this._$Ej ??= /* @__PURE__ */ new Map()).has(e) && (this._$Ej.set(e, a ?? t ?? this[e]), !0 !== i || a !== void 0) || (this._$AL.has(e) || (this.hasUpdated || n || (t = void 0), this._$AL.set(e, t)), !0 === r && this._$Em !== e && (this._$Eq ??= /* @__PURE__ */ new Set()).add(e));
	}
	async _$EP() {
		this.isUpdatePending = !0;
		try {
			await this._$ES;
		} catch (e) {
			Promise.reject(e);
		}
		let e = this.scheduleUpdate();
		return e != null && await e, !this.isUpdatePending;
	}
	scheduleUpdate() {
		return this.performUpdate();
	}
	performUpdate() {
		if (!this.isUpdatePending) return;
		if (!this.hasUpdated) {
			if (this.renderRoot ??= this.createRenderRoot(), this._$Ep) {
				for (let [e, t] of this._$Ep) this[e] = t;
				this._$Ep = void 0;
			}
			let e = this.constructor.elementProperties;
			if (e.size > 0) for (let [t, n] of e) {
				let { wrapped: e } = n, r = this[t];
				!0 !== e || this._$AL.has(t) || r === void 0 || this.C(t, void 0, n, r);
			}
		}
		let e = !1, t = this._$AL;
		try {
			e = this.shouldUpdate(t), e ? (this.willUpdate(t), this._$EO?.forEach((e) => e.hostUpdate?.()), this.update(t)) : this._$EM();
		} catch (t) {
			throw e = !1, this._$EM(), t;
		}
		e && this._$AE(t);
	}
	willUpdate(e) {}
	_$AE(e) {
		this._$EO?.forEach((e) => e.hostUpdated?.()), this.hasUpdated || (this.hasUpdated = !0, this.firstUpdated(e)), this.updated(e);
	}
	_$EM() {
		this._$AL = /* @__PURE__ */ new Map(), this.isUpdatePending = !1;
	}
	get updateComplete() {
		return this.getUpdateComplete();
	}
	getUpdateComplete() {
		return this._$ES;
	}
	shouldUpdate(e) {
		return !0;
	}
	update(e) {
		this._$Eq &&= this._$Eq.forEach((e) => this._$ET(e, this[e])), this._$EM();
	}
	updated(e) {}
	firstUpdated(e) {}
};
x.elementStyles = [], x.shadowRootOptions = { mode: "open" }, x[me("elementProperties")] = /* @__PURE__ */ new Map(), x[me("finalized")] = /* @__PURE__ */ new Map(), pe?.({ ReactiveElement: x }), (ue.reactiveElementVersions ??= []).push("2.1.2");
// node_modules/lit-html/lit-html.js
var ve = globalThis, ye = (e) => e, be = ve.trustedTypes, xe = be ? be.createPolicy("lit-html", { createHTML: (e) => e }) : void 0, Se = "$lit$", S = `lit$${Math.random().toFixed(9).slice(2)}$`, Ce = "?" + S, we = `<${Ce}>`, C = document, Te = () => C.createComment(""), Ee = (e) => e === null || typeof e != "object" && typeof e != "function", De = Array.isArray, Oe = (e) => De(e) || typeof e?.[Symbol.iterator] == "function", ke = "[ 	\n\f\r]", Ae = /<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g, je = /-->/g, Me = />/g, w = RegExp(`>|${ke}(?:([^\\s"'>=/]+)(${ke}*=${ke}*(?:[^ \t\n\f\r"'\`<>=]|("|')|))|$)`, "g"), Ne = /'/g, Pe = /"/g, Fe = /^(?:script|style|textarea|title)$/i, Ie = (e) => (t, ...n) => ({
	_$litType$: e,
	strings: t,
	values: n
}), T = Ie(1), E = Ie(2), D = Symbol.for("lit-noChange"), O = Symbol.for("lit-nothing"), Le = /* @__PURE__ */ new WeakMap(), k = C.createTreeWalker(C, 129);
function Re(e, t) {
	if (!De(e) || !e.hasOwnProperty("raw")) throw Error("invalid template strings array");
	return xe === void 0 ? t : xe.createHTML(t);
}
var ze = (e, t) => {
	let n = e.length - 1, r = [], i, a = t === 2 ? "<svg>" : t === 3 ? "<math>" : "", o = Ae;
	for (let t = 0; t < n; t++) {
		let n = e[t], s, c, l = -1, u = 0;
		for (; u < n.length && (o.lastIndex = u, c = o.exec(n), c !== null);) u = o.lastIndex, o === Ae ? c[1] === "!--" ? o = je : c[1] === void 0 ? c[2] === void 0 ? c[3] !== void 0 && (o = w) : (Fe.test(c[2]) && (i = RegExp("</" + c[2], "g")), o = w) : o = Me : o === w ? c[0] === ">" ? (o = i ?? Ae, l = -1) : c[1] === void 0 ? l = -2 : (l = o.lastIndex - c[2].length, s = c[1], o = c[3] === void 0 ? w : c[3] === "\"" ? Pe : Ne) : o === Pe || o === Ne ? o = w : o === je || o === Me ? o = Ae : (o = w, i = void 0);
		let d = o === w && e[t + 1].startsWith("/>") ? " " : "";
		a += o === Ae ? n + we : l >= 0 ? (r.push(s), n.slice(0, l) + Se + n.slice(l) + S + d) : n + S + (l === -2 ? t : d);
	}
	return [Re(e, a + (e[n] || "<?>") + (t === 2 ? "</svg>" : t === 3 ? "</math>" : "")), r];
}, Be = class e {
	constructor({ strings: t, _$litType$: n }, r) {
		let i;
		this.parts = [];
		let a = 0, o = 0, s = t.length - 1, c = this.parts, [l, u] = ze(t, n);
		if (this.el = e.createElement(l, r), k.currentNode = this.el.content, n === 2 || n === 3) {
			let e = this.el.content.firstChild;
			e.replaceWith(...e.childNodes);
		}
		for (; (i = k.nextNode()) !== null && c.length < s;) {
			if (i.nodeType === 1) {
				if (i.hasAttributes()) for (let e of i.getAttributeNames()) if (e.endsWith(Se)) {
					let t = u[o++], n = i.getAttribute(e).split(S), r = /([.?@])?(.*)/.exec(t);
					c.push({
						type: 1,
						index: a,
						name: r[2],
						strings: n,
						ctor: r[1] === "." ? We : r[1] === "?" ? Ge : r[1] === "@" ? Ke : Ue
					}), i.removeAttribute(e);
				} else e.startsWith(S) && (c.push({
					type: 6,
					index: a
				}), i.removeAttribute(e));
				if (Fe.test(i.tagName)) {
					let e = i.textContent.split(S), t = e.length - 1;
					if (t > 0) {
						i.textContent = be ? be.emptyScript : "";
						for (let n = 0; n < t; n++) i.append(e[n], Te()), k.nextNode(), c.push({
							type: 2,
							index: ++a
						});
						i.append(e[t], Te());
					}
				}
			} else if (i.nodeType === 8) {
				if (i.data === Ce) c.push({
					type: 2,
					index: a
				});
				else {
					let e = -1;
					for (; (e = i.data.indexOf(S, e + 1)) !== -1;) c.push({
						type: 7,
						index: a
					}), e += S.length - 1;
				}
			}
			a++;
		}
	}
	static createElement(e, t) {
		let n = C.createElement("template");
		return n.innerHTML = e, n;
	}
};
function A(e, t, n = e, r) {
	if (t === D) return t;
	let i = r === void 0 ? n._$Cl : n._$Co?.[r], a = Ee(t) ? void 0 : t._$litDirective$;
	return i?.constructor !== a && (i?._$AO?.(!1), a === void 0 ? i = void 0 : (i = new a(e), i._$AT(e, n, r)), r === void 0 ? n._$Cl = i : (n._$Co ??= [])[r] = i), i !== void 0 && (t = A(e, i._$AS(e, t.values), i, r)), t;
}
var Ve = class {
	constructor(e, t) {
		this._$AV = [], this._$AN = void 0, this._$AD = e, this._$AM = t;
	}
	get parentNode() {
		return this._$AM.parentNode;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	u(e) {
		let { el: { content: t }, parts: n } = this._$AD, r = (e?.creationScope ?? C).importNode(t, !0);
		k.currentNode = r;
		let i = k.nextNode(), a = 0, o = 0, s = n[0];
		for (; s !== void 0;) {
			if (a === s.index) {
				let t;
				s.type === 2 ? t = new He(i, i.nextSibling, this, e) : s.type === 1 ? t = new s.ctor(i, s.name, s.strings, this, e) : s.type === 6 && (t = new qe(i, this, e)), this._$AV.push(t), s = n[++o];
			}
			a !== s?.index && (i = k.nextNode(), a++);
		}
		return k.currentNode = C, r;
	}
	p(e) {
		let t = 0;
		for (let n of this._$AV) n !== void 0 && (n.strings === void 0 ? n._$AI(e[t]) : (n._$AI(e, n, t), t += n.strings.length - 2)), t++;
	}
}, He = class e {
	get _$AU() {
		return this._$AM?._$AU ?? this._$Cv;
	}
	constructor(e, t, n, r) {
		this.type = 2, this._$AH = O, this._$AN = void 0, this._$AA = e, this._$AB = t, this._$AM = n, this.options = r, this._$Cv = r?.isConnected ?? !0;
	}
	get parentNode() {
		let e = this._$AA.parentNode, t = this._$AM;
		return t !== void 0 && e?.nodeType === 11 && (e = t.parentNode), e;
	}
	get startNode() {
		return this._$AA;
	}
	get endNode() {
		return this._$AB;
	}
	_$AI(e, t = this) {
		e = A(this, e, t), Ee(e) ? e === O || e == null || e === "" ? (this._$AH !== O && this._$AR(), this._$AH = O) : e !== this._$AH && e !== D && this._(e) : e._$litType$ === void 0 ? e.nodeType === void 0 ? Oe(e) ? this.k(e) : this._(e) : this.T(e) : this.$(e);
	}
	O(e) {
		return this._$AA.parentNode.insertBefore(e, this._$AB);
	}
	T(e) {
		this._$AH !== e && (this._$AR(), this._$AH = this.O(e));
	}
	_(e) {
		this._$AH !== O && Ee(this._$AH) ? this._$AA.nextSibling.data = e : this.T(C.createTextNode(e)), this._$AH = e;
	}
	$(e) {
		let { values: t, _$litType$: n } = e, r = typeof n == "number" ? this._$AC(e) : (n.el === void 0 && (n.el = Be.createElement(Re(n.h, n.h[0]), this.options)), n);
		if (this._$AH?._$AD === r) this._$AH.p(t);
		else {
			let e = new Ve(r, this), n = e.u(this.options);
			e.p(t), this.T(n), this._$AH = e;
		}
	}
	_$AC(e) {
		let t = Le.get(e.strings);
		return t === void 0 && Le.set(e.strings, t = new Be(e)), t;
	}
	k(t) {
		De(this._$AH) || (this._$AH = [], this._$AR());
		let n = this._$AH, r, i = 0;
		for (let a of t) i === n.length ? n.push(r = new e(this.O(Te()), this.O(Te()), this, this.options)) : r = n[i], r._$AI(a), i++;
		i < n.length && (this._$AR(r && r._$AB.nextSibling, i), n.length = i);
	}
	_$AR(e = this._$AA.nextSibling, t) {
		for (this._$AP?.(!1, !0, t); e !== this._$AB;) {
			let t = ye(e).nextSibling;
			ye(e).remove(), e = t;
		}
	}
	setConnected(e) {
		this._$AM === void 0 && (this._$Cv = e, this._$AP?.(e));
	}
}, Ue = class {
	get tagName() {
		return this.element.tagName;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	constructor(e, t, n, r, i) {
		this.type = 1, this._$AH = O, this._$AN = void 0, this.element = e, this.name = t, this._$AM = r, this.options = i, n.length > 2 || n[0] !== "" || n[1] !== "" ? (this._$AH = Array(n.length - 1).fill(/* @__PURE__ */ new String()), this.strings = n) : this._$AH = O;
	}
	_$AI(e, t = this, n, r) {
		let i = this.strings, a = !1;
		if (i === void 0) e = A(this, e, t, 0), a = !Ee(e) || e !== this._$AH && e !== D, a && (this._$AH = e);
		else {
			let r = e, o, s;
			for (e = i[0], o = 0; o < i.length - 1; o++) s = A(this, r[n + o], t, o), s === D && (s = this._$AH[o]), a ||= !Ee(s) || s !== this._$AH[o], s === O ? e = O : e !== O && (e += (s ?? "") + i[o + 1]), this._$AH[o] = s;
		}
		a && !r && this.j(e);
	}
	j(e) {
		e === O ? this.element.removeAttribute(this.name) : this.element.setAttribute(this.name, e ?? "");
	}
}, We = class extends Ue {
	constructor() {
		super(...arguments), this.type = 3;
	}
	j(e) {
		this.element[this.name] = e === O ? void 0 : e;
	}
}, Ge = class extends Ue {
	constructor() {
		super(...arguments), this.type = 4;
	}
	j(e) {
		this.element.toggleAttribute(this.name, !!e && e !== O);
	}
}, Ke = class extends Ue {
	constructor(e, t, n, r, i) {
		super(e, t, n, r, i), this.type = 5;
	}
	_$AI(e, t = this) {
		if ((e = A(this, e, t, 0) ?? O) === D) return;
		let n = this._$AH, r = e === O && n !== O || e.capture !== n.capture || e.once !== n.once || e.passive !== n.passive, i = e !== O && (n === O || r);
		r && this.element.removeEventListener(this.name, this, n), i && this.element.addEventListener(this.name, this, e), this._$AH = e;
	}
	handleEvent(e) {
		typeof this._$AH == "function" ? this._$AH.call(this.options?.host ?? this.element, e) : this._$AH.handleEvent(e);
	}
}, qe = class {
	constructor(e, t, n) {
		this.element = e, this.type = 6, this._$AN = void 0, this._$AM = t, this.options = n;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	_$AI(e) {
		A(this, e);
	}
}, Je = ve.litHtmlPolyfillSupport;
Je?.(Be, He), (ve.litHtmlVersions ??= []).push("3.3.3");
var Ye = (e, t, n) => {
	let r = n?.renderBefore ?? t, i = r._$litPart$;
	if (i === void 0) {
		let e = n?.renderBefore ?? null;
		r._$litPart$ = i = new He(t.insertBefore(Te(), e), e, void 0, n ?? {});
	}
	return i._$AI(e), i;
}, Xe = globalThis, j = class extends x {
	constructor() {
		super(...arguments), this.renderOptions = { host: this }, this._$Do = void 0;
	}
	createRenderRoot() {
		let e = super.createRenderRoot();
		return this.renderOptions.renderBefore ??= e.firstChild, e;
	}
	update(e) {
		let t = this.render();
		this.hasUpdated || (this.renderOptions.isConnected = this.isConnected), super.update(e), this._$Do = Ye(t, this.renderRoot, this.renderOptions);
	}
	connectedCallback() {
		super.connectedCallback(), this._$Do?.setConnected(!0);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._$Do?.setConnected(!1);
	}
	render() {
		return D;
	}
};
j._$litElement$ = !0, j.finalized = !0, Xe.litElementHydrateSupport?.({ LitElement: j });
var Ze = Xe.litElementPolyfillSupport;
Ze?.({ LitElement: j }), (Xe.litElementVersions ??= []).push("4.2.2");
// node_modules/@lit/reactive-element/decorators/property.js
var Qe = {
	attribute: !0,
	type: String,
	converter: he,
	reflect: !1,
	hasChanged: ge
}, $e = (e = Qe, t, n) => {
	let { kind: r, metadata: i } = n, a = globalThis.litPropertyMetadata.get(i);
	if (a === void 0 && globalThis.litPropertyMetadata.set(i, a = /* @__PURE__ */ new Map()), r === "setter" && ((e = Object.create(e)).wrapped = !0), a.set(n.name, e), r === "accessor") {
		let { name: r } = n;
		return {
			set(n) {
				let i = t.get.call(this);
				t.set.call(this, n), this.requestUpdate(r, i, e, !0, n);
			},
			init(t) {
				return t !== void 0 && this.C(r, void 0, e, t), t;
			}
		};
	}
	if (r === "setter") {
		let { name: r } = n;
		return function(n) {
			let i = this[r];
			t.call(this, n), this.requestUpdate(r, i, e, !0, n);
		};
	}
	throw Error("Unsupported decorator location: " + r);
};
function M(e) {
	return (t, n) => typeof n == "object" ? $e(e, t, n) : ((e, t, n) => {
		let r = t.hasOwnProperty(n);
		return t.constructor.createProperty(n, e), r ? Object.getOwnPropertyDescriptor(t, n) : void 0;
	})(e, t, n);
}
// node_modules/@lit/reactive-element/decorators/state.js
function N(e) {
	return M({
		...e,
		state: !0,
		attribute: !1
	});
}
var et = {
	menu: {
		label: "Main menu",
		plan: "Plan",
		sets: "Sets",
		battery: "Battery",
		settings: "Settings",
		diagnostics: "Diagnostics",
		savings: "Savings",
		stroom: "Power",
		sidebar: "Home Assistant menu"
	},
	header: {
		live: "Active",
		shadow: "Shadow",
		live_title: "ZEPHYR controls the battery",
		shadow_title: "ZEPHYR does not control the battery"
	},
	mode: {
		standby: "Standby",
		zero_meter: "Zero on the meter",
		fast_charge: "Fast charge",
		fast_discharge: "Fast discharge",
		dynamic_forecasting: "Dynamic Forecasting"
	},
	action: {
		standby: "Standby",
		charge: "Charging",
		deliver: "Delivering",
		hold: "Holding",
		hold_export: "Holding, solar to the grid",
		export: "Exporting",
		blocked: "Blocked",
		calibration: "Calibration",
		empty: "Empty",
		full: "Full"
	},
	now: {
		title: "Now",
		waiting: "Waiting for the first measurement…",
		shadow_note: "Shadow mode: you see what ZEPHYR would do, but it does not control the battery.",
		p1_import: "Grid · import",
		p1_export: "Grid · export",
		p1_zero: "Grid",
		p1_computed: "Computed",
		p1_measured: "measured",
		p1_computed_hint: "Computed: what the meter would show if ZEPHYR were in control. Measured now: {measured}.",
		curtail_shadow: "Would curtail to {pct} % now (shadow mode: writes nothing).",
		p1_measured_both: "measured: grid {grid}, battery {battery}",
		curtail_title: "Curtailed (low export price)",
		curtail_sets: "Zendure set",
		curtail_no_export: "does not export",
		curtail_off: "off",
		curtail_pct: "at {pct} %",
		curtail_off_zephyr: "off (by ZEPHYR)",
		curtail_starting: "starting up…"
	},
	battery: {
		title: "Battery",
		of: "{energy} of {capacity}",
		limits: "Limits {min}–{max} %",
		buffer: "buffer {value} %",
		sets: "{online} of {total} sets online",
		set: "1 set",
		set_offline: "set offline",
		unknown: "No data from the set yet",
		rte_title: "Round-trip efficiency: delivered ÷ charged, corrected for the change in SoC, over the last 7 days (or fewer if the cost log is shorter). Same as on the screen Accu.",
		eta_empty: "Empty in",
		eta_full: "Full in",
		eta_hm: "±{h} h {m} min",
		eta_m: "±{m} min",
		eta_days: "±{d} days",
		eta_title: "At the power of now, to the lower limit (with buffer) or the upper limit. An estimate: the power changes with use and the plan.",
		rte_label: "Efficiency",
		rte_meter_title: "Meter: what went in and out at the socket, stand-by included. Set: what the set reports itself, with the change in SOC taken into account. The difference is mostly the set's own use at rest.",
		usable_title: "What the sets can still deliver: the charge above the minimum state of charge, times the delivering efficiency. What comes out at the socket; the buffer counts here.",
		stored_cost_partial: "over {kwh}",
		stored_cost_title: "What the energy in the battery cost, from the cost log (updated every quarter). Charged from the grid counts at that quarter's all-in price, solar surplus at the export price given up. Charged: the average price per kWh that went in. Losses do not change it; the cost log books them as a loss. Delivering takes off a proportional share.",
		stored_cost_out_title: "An estimate: the price per kWh charged divided by the round-trip efficiency the planner uses ({rt} %). So it includes the losses of charging and of delivering, and compares with buying from the grid now. The real efficiency depends on the power, the temperature and the SOC.",
		usable_k: "Usable",
		stored_cost_k: "Cost of contents",
		stored_cost_out_k: "Out of the battery",
		stored_cost_out_v: "approx. {out} ct/kWh",
		rte_set_v: "set {value}",
		rte_week_k: "Efficiency this week",
		stored_cost_avg_v: "charged {ct} ct/kWh"
	},
	next: {
		title: "Next step",
		in: "in {time}",
		now: "now",
		hours: "{h} h {m} min",
		minutes: "{m} min",
		at: "{time} · {action}",
		tomorrow: "tomorrow {time} · {action}",
		charge: "{kwh} from the grid, {price} on average.",
		deliver: "{kwh} from the battery; power then costs {price} on average.",
		export: "{kwh} exported for {price} on average.",
		hold: "The battery keeps its charge; power then costs {price} on average.",
		hold_export: "The battery keeps its charge and solar goes to the grid: exporting pays more now than storing; power then costs {price} on average.",
		indicative: "Indicative: tomorrow's prices are not known yet.",
		none: "No more changes in the plan.",
		no_price_source: "Choose a price source in the options to get a plan.",
		no_prices: "No prices since {time}; ZEPHYR keeps the grid at zero.",
		price_now: "Power costs {price} now",
		on_day: "{day} {time} · {action}"
	},
	status: {
		loading: "Loading ZEPHYR…",
		not_loaded: "ZEPHYR is not loaded. Check the integration under Settings → Devices & services.",
		disconnected: "No connection to Home Assistant. The values below are from {time}.",
		reloading: "ZEPHYR is reloading…",
		coming: "This screen comes in a later version of the panel.",
		panel_stale: "The panel in this browser is not the panel of ZEPHYR {version} (build {panel}, expected {disk}). Restart Home Assistant and reload the page (Ctrl+F5); if that does not help, download ZEPHYR again in the Marketplace.",
		reload: "Reload"
	},
	plan: {
		title: "Prices and plan",
		title_today: "today",
		title_tomorrow: "tomorrow",
		title_both: "today and tomorrow",
		period: "Period",
		today: "Today",
		tomorrow: "Tomorrow",
		both: "48 hours",
		now: "Now · {time}",
		per_kwh: "per kWh, all-in",
		unknown: "not known yet",
		expected_at: "usually around 13:00",
		known_at: "known since {time}",
		sun_day: "sun expected {kwh}",
		sun_today: "sun today {kwh}",
		sun_rest: "{kwh} still to come",
		stats: "avg {avg} · lowest {low} · highest {high}",
		no_prices: "No prices for now. ZEPHYR keeps the grid at zero until prices are back.",
		reserve: "Saved prices: the price source has no price for now yet.",
		indicative: "Tomorrow's prices are not known yet. The plan for tomorrow is indicative (today's pattern, striped).",
		indicative_forecast: "Tomorrow's prices are not known yet. The plan for tomorrow uses the {name} forecast (striped).",
		no_quarters: "No prices for this period.",
		now_short: "now",
		indicative_short: "indicative",
		tip_buy: "Buy {price}",
		tip_sell: "Export {price}",
		tip_soc: "SOC after this quarter {soc}",
		tip_energy: "Solar {solar} · house {load}",
		aria: "Prices per quarter; lowest {low} at {low_time}, highest {high} at {high_time}. Arrow keys show a quarter.",
		legend_price: "Price per quarter",
		legend_soc: "SOC expected",
		mode_note: "ZEPHYR is not following this plan now, because the mode {mode} is selected.",
		shadow_note: "Shadow mode is on. You see what ZEPHYR would do, but it does not control the battery.",
		tip_empty: "Battery at minimum: delivers as soon as there is charge again",
		legend_empty: "Battery at minimum",
		legend_soc_past: "SOC measured",
		actual: "actual",
		no_record: "Not recorded (HA was off)",
		tip_soc_past: "SOC after this quarter {soc} (measured)",
		tip_energy_past: "Solar {solar} · house {load}",
		legend_solar: "Solar",
		tip_skip_start_cost: "Not charged: a separate charge start does not pay",
		tip_airco: "Not from the battery {kwh}",
		legend_solar_over: "Solar to spare (battery can charge)",
		spread: "spread {value}",
		spread_title: "How much higher the price in the most expensive quarter is than the day's mean. A rough measure of what delivering at the most expensive moments earns, before losses (about 14 %) and wear. With a mean around zero or negative: the difference in euro.",
		tip_appliances: "Appliances: {kwh}",
		runs_label: "Planned appliances",
		curtail_mark: "Solar surplus is curtailed",
		tip_curtail: "Export price {price}: solar surplus {kwh} is curtailed",
		tip_export_cost: "Exporting costs {euro} (no curtailing set up)",
		neg_today: "Today {hours} h of negative export price. Curtailing is off; that is expected to cost {euro}.",
		neg_tomorrow: "Tomorrow {hours} h of negative export price. Curtailing is off; that is expected to cost {euro}.",
		neg_both: "Today and tomorrow {hours} h of negative export price. Curtailing is off; that is expected to cost {euro}.",
		neg_link: "Change the setting →",
		legend_negative: "Negative export price",
		fc_would: "would {action} now",
		fc_used: "plan uses it",
		fc_source: "source: {name}",
		fc_action_L: "charge",
		fc_action_H: "hold",
		fc_action_H0: "hold, solar to the grid",
		fc_action_N: "deliver",
		fc_action_X: "export",
		fc_label: "Forecast",
		fc_stats: "avg. {avg} · lowest {lowat} · highest {at}",
		fc_info: "for information only",
		legend_price_bands: "Price: low · normal · high",
		fc_info_label: "What the forecast in the chart means",
		fc_info_bar_low: "Bar: the price the planner uses, the low side of the forecast.",
		fc_info_bar_mid: "Bar: the price the planner uses, the middle forecast.",
		fc_info_line: "Dashed line: the middle forecast.",
		fc_info_band: "Area: the band from low to high. About 8 in 10 prices fall inside it.",
		fc_info_careful: "The planner is careful and uses the low side of the forecast.",
		fc_old: "Forecast of {when}: {h} hours old at the first forecast quarter.",
		fc_anchor: "Adjusted by {d} to the last known prices, fading over 24 hours.",
		force: "Force charging",
		force_title: "Fill the battery?",
		force_more: "Charges the battery full on the cheapest quarters of the known prices, also when it does not pay. Switches off by itself when the battery is full.",
		force_on: "Charging forced since {time} – until full.",
		force_stop: "Stop",
		force_link: "Fill it anyway",
		force_now: "Charging forced – charging now until full.",
		force_at: "Charging forced – charges from {time} until full.",
		force_at_tomorrow: "Charging forced – charges tomorrow from {time} until full.",
		force_full: "Charging forced – the battery is already full.",
		force_none: "Charging forced, but the plan has no charging quarter within the known prices.",
		force_since: "On since {time}",
		spread2: "spread {diff}",
		spread2_from: "charging and delivering pays from {be}",
		spread2_how: "Mean of the {n} most expensive minus the {n} cheapest quarters ({kwh}, what the battery can charge): {high} − {low} = {diff}.",
		spread2_pays: "Charging from the grid only pays above about {be}: losses, wear and grid charging costs.",
		spread2_market: "On the bare market price: {pct} %.",
		spread2_later: "The plan may also keep the charge for a more expensive day.",
		spread2_gain: "Full battery ({kwh}) charged and delivered: about {eur} gain",
		spread2_loss: "Full battery ({kwh}) charged and delivered: about {eur} loss",
		markup_missing: "The markup on purchase is missing ({supplier} does not publish it): the prices below are about 1–3 ct too low.",
		markup_missing_link: "Fill it in",
		tip_breaker: "Charging max {kw} (breaker shared with {names})",
		tip_breaker_plain: "Charging max {kw} (shared breaker)",
		fc_band_low: "The planner uses the bottom of the band, widened {x}× because the forecast was often off.",
		fc_band_link: "Value from the band",
		all: "All",
		title_all: "all days",
		tip_sell_bonus: "Export {price} (+{pct} % solar bonus)",
		legend_bonus: "Solar bonus on export",
		estimate_pattern: "{date} is an estimate: the pattern of the day before. The plan uses it with a margin; totals and savings leave it out.",
		estimate_forecast: "{date} is an estimate from the {name} forecast. The plan uses it with a margin; totals and savings leave it out.",
		forecast_only: "From {date}: only the forecast of {name} (striped, with its band). The plan does not count it yet; the prices come tomorrow around 13:00.",
		day_after: "Day after tomorrow",
		day_after_source: "forecast of {name}, not yet known",
		all72: "72 hours",
		title_all72: "today to the day after tomorrow",
		forecast_both: "Tomorrow's prices are not known yet: the plan uses the forecast of {name} for tomorrow (striped). From {date} only the forecast is shown; the plan does not use it yet. The prices come around 13:00.",
		plan_card_title: "Schedule",
		plan_card_sub: "Tap an appliance to plan a run. For the charge point you set a reservation.",
		flex_label: "Charging reservations",
		flex_title: "Charging reservations",
		flex_line: "{name} · {from}–{to} · {kw} kW · {kwh} · ± {cost}",
		flex_line_via: "{name} · {from}–{to} · {kw} kW · {kwh} · ± {cost} · via {via}",
		flex_battery_waits: "the battery does not charge in this block",
		flex_battery_limit: "the battery charges at most {w} in this block",
		flex_battery_limit_per_set: "the battery charges at most {w} per set in this block",
		tip_flex: "Charging reservation {name}: {kw} kW (via {via})",
		tip_flex_hold: "Charging reservation {name}: {kw} kW (via {via}); the battery does not charge",
		tip_flex_limit: "Charging reservation {name}: {kw} kW (via {via}); the battery charges at most {w}",
		tip_flex_limit_per_set: "Charging reservation {name}: {kw} kW (via {via}); the battery charges at most {w} per set",
		legend_flex: "Charging reservation",
		own_title: "Planned by ZEPHYR",
		own_line_parts: "{name} · {from}–{to} in {n} parts · {kw} kW · {kwh} · ± {cost}",
		tip_own: "{name}: {kw} kW, planned by ZEPHYR",
		legend_own: "Planned by ZEPHYR",
		legend_sell: "Export price",
		sell_split: "In the bar",
		sell_line: "As a line",
		sell_off: "Off",
		legend_sell_part: "Export (faint lower part; the difference above it)",
		tip_spread: "Difference {price}"
	},
	blocks: {
		title: "Blocks",
		none: "No blocks in the plan.",
		tomorrow: "tomorrow",
		charge: "{kwh} · avg {price}",
		deliver: "{kwh} · power avg {price}",
		hold: "power avg {price}",
		hold_export: "solar to the grid · power avg {price}",
		export: "{kwh} · avg {price}",
		what_charge: "Charging from the grid",
		what_deliver: "Delivering to the house",
		what_hold: "Holding",
		what_export: "Export surplus",
		indicative: "indicative",
		title_today: "Blocks today",
		title_tomorrow: "Blocks tomorrow",
		title_both: "Blocks, 48 hours",
		none_tomorrow: "No blocks for tomorrow yet.",
		solar: "charges ± {kwh} from solar",
		what_hold_export: "Holding",
		title_all: "Blocks, all days",
		what_sun: "Sun covers the house",
		sun_export: "surplus to the grid · export avg. {price}",
		sun_hold: "the battery has nothing to deliver",
		day_today: "Today",
		day_tomorrow: "Tomorrow",
		day_yesterday: "Yesterday",
		until: "until {when}"
	},
	why: {
		title: "Why this plan",
		cheapest: "Cheapest charging: {time} ({price} on average).",
		peak: "Most expensive moment: {time} ({price}). That is where the battery saves the most.",
		no_charge: "Charging from the grid is not cheaper than waiting in this period; the battery uses what it has.",
		indicative: "Tomorrow is still indicative; prices usually come around 13:00 and the plan is then recalculated.",
		title_today: "Why this plan, today",
		title_tomorrow: "Why this plan, tomorrow",
		title_both: "Why this plan",
		solar: "The sun charges the battery {day}between {from} and {to} (± {kwh}).",
		b: {
			cost: "A kWh then costs {cost} in the battery (loss and wear included).",
			later: "Later it replaces power at {later} on average.",
			later_gain: "Later it replaces power at {later} on average: saves about {gain}.",
			limit_full: "At {time} the battery is full ({soc}).",
			limit_enough: "Up to {soc}: charging more gains nothing later.",
			earlier_dearer: "Charging earlier costs more: before {time} {price}.",
			charge_solar: "Solar surplus goes into the battery.",
			hold_for_later: "The battery charge is worth more later: from {from} {later} on average.",
			hold_for_later_peak: "The battery charge is worth more later: from {from} {later} on average, peak {peak} at {at}.",
			hold_wait_cheaper: "The battery is empty; charging waits for {time}, then {price}.",
			hold_empty: "The battery is empty and charging from the grid does not pay now.",
			buffer: "The planner keeps a {buffer} buffer for unexpected use (setting Buffer). If use turns out higher, the battery delivers down to {min}.",
			hold_full: "The battery is full; delivering does not pay now.",
			hold_no_gain: "Delivering now gains no more than keeping it: the price does not rise later.",
			hold_calibration: "Calibration: the battery stays full until the set is done.",
			hold_export: "Solar goes to the grid for {price} per kWh; the battery keeps its charge.",
			deliver: "Power then costs {later} where the battery delivers, more than the {cost} the charge cost.",
			deliver_start: "Power then costs {later} on average; the battery delivers what was already in it.",
			export: "Exporting earns {price} per kWh, more than recharging later costs ({later}).",
			export_plain: "Exporting earns {price} per kWh.",
			empty_from: "Empty from {time}",
			avg: "avg. {price}",
			no_grid_charge_title: "No charging from the grid",
			no_grid_charge: "Charging from the grid does not pay: the gap between low and high prices is too small for the loss of charging and delivering and the costs.",
			saving_today: "Expected for the rest of today: {cost} power cost, without battery {without} · saving about {saving}",
			saving_day: "Expected {day}: {cost} power cost, without battery {without} · saving about {saving}",
			buffer_used_title: "Buffer used from {time}",
			buffer_used: "The battery delivers {kwh} from the buffer ({buffer}): at {time} it recharges cheaper.",
			buffer_used_no_refill: "The battery delivers {kwh} from the buffer ({buffer}): it recharges cheaper later.",
			limit_solar: "No further: during the day the sun fills the battery (± {kwh}).",
			sun_today: "Sun today ± {kwh}",
			sun_day: "Sun {day} ± {kwh}",
			sun_to_battery: "{kwh} into the battery",
			sun_to_house: "{kwh} straight to the house",
			sun_to_grid: "{kwh} to the grid",
			sun_no_battery: "{parts}; nothing left for the battery.",
			room_solar: "Making room for the sun: from {time} the battery would be full and {kwh} of sun would no longer fit (it would go to the grid at {price}).",
			room_export_solar: "Exporting now earns {now}; later the same sun would earn {then}.",
			room_gain: "Saves about {gain}.",
			room_negative: "Making room for negative prices: {from}–{to} charging pays you (lowest {price}), and then {kwh} of room is needed.",
			room_negative_short: "Making room for negative prices ({from}–{to}, lowest {price}).",
			skip_start_cost: "{from}–{to} (avg. {price}) not charged on its own: a separate charge start costs {cost} and saves ± {gain}. Charges in the block {block_from}–{block_to}.",
			room_foot_solar: "The plan makes {kwh} of room for the sun before {time}.",
			room_foot_negative: "The plan makes {kwh} of room for negative prices before {time}.",
			no_grid_charge_small: "Charging from the grid would bring at most {eur}; the plan leaves it.",
			no_grid_charge_pair: "Best pair: charge at {t1} for {p1}, use at {t2} for {p2}.",
			no_grid_charge_full: "Charging from the grid is not needed: the battery is (nearly) full.",
			no_grid_charge_covered: "Charging from the grid is not needed: what is in the battery now already covers the expensive quarters.",
			deliver_small: "The battery uses its last charge here ({later}); the gain is small.",
			deliver_empty: "Empty from {time}; after that the house runs on the grid.",
			hold_for_forecast: "Holding for {day}: expected {forecast} (± {margin}), {when} could get {known}.",
			paused_for_excluded: "Expected {kwh} of not-from-battery use {from}–{to}; so the battery does not charge from the grid then.",
			no_export_bonus: "No export from the battery: inside the window of the solar bonus ({from}–{to}) the terms of {supplier} do not allow it.",
			no_export_bonus_plain: "No export from the battery: inside the window of the solar bonus ({from}–{to}) your supplier's terms do not allow it.",
			house_temperature_more_tomorrow: "Colder tomorrow: about {kwh} more use expected.",
			house_temperature_less_tomorrow: "Milder tomorrow: about {kwh} less use expected.",
			house_temperature_more_today: "Colder today: about {kwh} more use expected.",
			house_temperature_less_today: "Milder today: about {kwh} less use expected.",
			boiler_short: "{name}: only {planned} of the {need} still needed fits before {until}. There are too few hours left, or too little room on the grid connection.",
			export_best: "Exporting at {at} pays most: {sell} (with +{pct} % solar bonus), more than at {compare_at} ({compare_sell}).",
			export_best_only: "Exporting at {at}: {sell}, with +{pct} % solar bonus.",
			sun_export: "The sun covers the house; the battery has nothing to deliver. The surplus goes to the grid for {price} per kWh.",
			sun_hold: "The sun covers the house; the battery has nothing to deliver.",
			tiny_demand: "The house asks very little now (±{w} W); delivering brings almost nothing.",
			moved_for_flex: "Battery charging moved from {from} to {to} for the charging reservation of {name} (via {via}).",
			moved_for_flex_plain: "Battery charging moved from {from} to {to} for the charging reservation of {name}.",
			hold_for_flex: "{from}–{to}: the battery does not charge from the grid during the charging reservation of {name} (via {via}).",
			hold_for_flex_plain: "{from}–{to}: the battery does not charge from the grid during the charging reservation of {name}.",
			moved_for_flex_none: "The battery does not charge at {from}, because of the charging reservation of {name} (via {via}).",
			moved_for_flex_none_plain: "The battery does not charge at {from}, because of the charging reservation of {name}.",
			hold_for_flex_hold: "{from}–{to}: the battery does not charge or deliver during the charging reservation of {name} (via {via}).",
			hold_for_flex_hold_plain: "{from}–{to}: the battery does not charge or deliver during the charging reservation of {name}."
		},
		title_all: "Why this plan"
	},
	sets: /* @__PURE__ */ JSON.parse("{\"none\":\"No set found yet.\",\"summary\":\"Summary\",\"batteries\":\"Batteries\",\"all_online\":\"{n} · all online\",\"some_offline\":\"{n} · not all online\",\"soc_spread\":\"SOC spread\",\"cell_spread_today\":\"Cell spread today\",\"set\":\"Set {n}\",\"packs_n\":\"{n} batteries\",\"power\":\"Power\",\"solar\":\"Solar\",\"inverter\":\"Inverter\",\"last_full\":\"Last 100 %\",\"today\":\"today\",\"unknown\":\"unknown\",\"switches\":\"Switches\",\"switches_n\":\"{n} in 24 h\",\"switches_tip\":\"of which asked by ZEPHYR: {n}\",\"limits\":\"Limits in the set\",\"add\":\"+ Add set\",\"max_sets\":\"At most 6 sets\",\"in_set\":\"Batteries in the set\",\"pack_power_note\":\"Power on the battery side · − = delivering\",\"built_in\":\"Built-in\",\"pack\":\"Battery {n}\",\"unknown_type\":\"unknown type\",\"temp\":\"Temperature\",\"cells\":\"Cells\",\"cell_delta\":\"Cell difference\",\"cell\":{\"good\":\"Good\",\"balancing\":\"Balancing\",\"imbalance\":\"Imbalance\",\"null\":\"–\"},\"cell_note\":\"Cell difference = highest minus lowest cell voltage in the battery (the set reports per 10 mV). In the middle of the charge it says little: the voltage of LiFePO4 is flat there. It is judged when the battery is (nearly) full with a small current (at most 0.1 C): up to 30 mV Good, up to 100 mV Balancing (normal near full; the set works it away), above that Imbalance.\",\"activity_title\":\"Activity · last 24 hours\",\"no_activity\":\"No quarters in the cost log yet.\",\"status\":{\"offline\":\"Offline\",\"fault\":\"Fault\",\"calibrating\":\"Calibrating\",\"bypass\":\"Bypass\",\"standby\":\"Standby\",\"charging\":\"Charging\",\"discharging\":\"Delivering\",\"full\":\"Full\",\"empty\":\"Empty\",\"unused\":\"Off\"},\"not_judged\":\"judged when full\",\"not_judged_title\":\"The cell difference is judged when the battery is (nearly) full and the current is small.\",\"days_title\":\"Battery totals · last 7 days\",\"days_solar\":\"charged from solar\",\"days_grid\":\"charged from grid\",\"days_house\":\"delivered to house\",\"days_export\":\"delivered to grid\",\"days_note\":\"kWh at the battery side of the inverter (AC) · today so far\",\"days_up\":\"charged ↑\",\"days_down\":\"delivered ↓\",\"days_charged\":\"Charged\",\"days_charged_sub\":\"solar + grid\",\"days_delivered\":\"Delivered\",\"days_delivered_sub\":\"house + grid\",\"days_cycles\":\"Cycles\",\"days_soc\":\"SoC\",\"days_soc_sub\":\"lowest – highest\",\"days_week\":\"Week\",\"days_week_charged\":\"charged {kwh} kWh (solar {solar} · grid {grid})\",\"days_week_delivered\":\"delivered {kwh} kWh\",\"days_week_cycles\":\"{n} cycles\",\"days_week_efficiency\":\"efficiency {pct}\",\"days_week_price\":\"from grid avg. {price}/kWh\",\"days_explain\":\"Cycles = delivered ÷ usable capacity ({usable} kWh between the limits). Efficiency = delivered ÷ charged over the week, corrected for the change in SoC. From the cost log, per closed quarter.\",\"days_n\":\"{n} days\",\"edit_aria\":\"Edit {name}\",\"phase_unknown\":\"phase ?\",\"phases\":\"Phases\",\"phase_unknown_note\":\"Phase unknown: ZEPHYR then assumes the worst case.\",\"edit_title\":\"Edit {name}\",\"close\":\"Close\",\"name\":\"Name\",\"phase\":\"Phase\",\"phase_dont_know\":\"Don't know\",\"recognise\":\"Recognise\",\"model\":\"Model\",\"serial\":\"Serial number\",\"copy\":\"copy\",\"copied\":\"copied\",\"ip\":\"IP address\",\"power_now\":\"Power now\",\"live\":\"live\",\"recognise_help\":\"The serial number is on the inverter's rating plate and in the Zendure app. To recognise a set: switch something on and see which set's power changes. The phase is needed to protect the main fuse when charging from the grid.\",\"cancel\":\"Cancel\",\"save\":\"Save\",\"packs_1\":\"1 battery\",\"max_charge\":\"Charge max {w}\",\"max_deliver\":\"Deliver max {w}\",\"model_max\":\"(model: {w})\",\"limits_more\":\"More about the maximum power\",\"limits_lower\":\"The set itself reports {w}. That was probably set in the Zendure app or by another system. ZEPHYR keeps to what the set reports.\",\"blocked_charge\":\"Charging blocked (0 W): the set reports max charge 0 W.\",\"blocked_deliver\":\"Delivering blocked (0 W): the set reports max deliver 0 W.\",\"limit_changed_charge\":\"charge changed at {time} (was {w})\",\"limit_changed_deliver\":\"deliver changed at {time} (was {w})\",\"together\":\"Together\",\"asked\":\"asked {w}\",\"asked_label\":\"Asked\",\"dist_active\":\"active\",\"dist_rest\":\"resting\",\"dist_blocked\":\"Start failed, skipped for a while ({min} min).\",\"start_time\":\"Start time\",\"start_time_v\":\"cold {cold} s, awake {awake} s\",\"og\":{\"title\":\"Off-grid socket\",\"on\":\"On\",\"off\":\"Off\",\"eco\":\"Economic\",\"power_now\":\"{w} now\",\"off_now\":\"Switched off\",\"waiting\":\"Waiting for the set…\",\"failed\":\"The set did not take it and is still {state}. Try again or check the Zendure app.\",\"shadow\":\"Shadow mode: ZEPHYR does not switch the socket.\",\"awake\":\"Delivering power: the set does not go into standby.\"},\"sf\":{\"now_deliver\":\"Delivering {w} kW of {limit} kW, since {since}\",\"now_charge\":\"Charging {w} kW of {limit} kW, since {since}\",\"cause_heat\":\"Probably too warm: {temps}.\",\"cause_low_soc\":\"Battery nearly empty; the set limits itself.\",\"cause_unknown\":\"The set gives no reason.\",\"inv\":\"inverter {c} °C\",\"pack\":\"battery {c} °C\",\"holds\":\"ZEPHYR asks no more than the set reaches.\",\"past_1\":\"Last 24 h once less than asked:\",\"past_n\":\"Last 24 h {n} times less than asked, last:\",\"last\":\"{from}–{until}, avg {mean} of {limit} kW ({cause}).\",\"short_heat\":\"heat\",\"short_low_soc\":\"nearly empty\",\"short_unknown\":\"reason unknown\",\"holds_heat\":\"ZEPHYR asks no more than the set reaches and goes back up as it cools down.\",\"cause_stuck\":\"The set seems stuck: its power does not follow the command. Restart the set: off with the button (6 s), wait 3 minutes, on again.\",\"short_stuck\":\"seems stuck\",\"cause_pack_low\":\"Limited: one battery is nearly empty or full ({min}–{max} %); the set follows that battery. A restart does not help.\",\"cause_pack_imbalance\":\"Limited: the batteries are apart ({min}–{max} %); the set balances them. A restart does not help.\",\"short_pack_low\":\"one battery nearly empty/full\",\"short_pack_imbalance\":\"balancing batteries\",\"cause_near_full\":\"Battery nearly full: the set slows down charging itself. A restart does not help.\",\"short_near_full\":\"nearly full\",\"cause_set_limit\":\"The set does not charge faster than this, likely because of its number of batteries. ZEPHYR learns it and plans with it. A restart does not help.\",\"short_set_limit\":\"the set's own maximum\"},\"cycles_before\":\"Cycles before ZEPHYR\",\"cycles_before_help\":\"ZEPHYR counts from its installation. Fill in what the set already had (e.g. from the Zendure app) if you want to see the total. Another integration may count cycles differently; small differences are normal. Empty = 0.\",\"cycles_before_bad\":\"Enter a number between 0 and 100,000.\",\"cal_short\":\"Calibrating · delivering waits until {until} at the latest\",\"cal_latest\":\"delivering again by {until}\",\"cal_what\":\"The set adjusts its state of charge and does not deliver meanwhile; charging is allowed. Then ZEPHYR delivers by the plan again.\",\"calibrating_packs\":\"While calibrating, a battery may rest or show another state of charge; that is part of it.\",\"cal_stat\":\"Calibration\",\"cal_stat_v\":\"running · until {until} at the latest\",\"calibrating_since\":\"Calibrating since {since}\",\"calibrating_note\":\"The set is correcting its state of charge. Delivering waits until it is done, at the latest until {until}; charging is allowed.\",\"pack_idle\":\"Not taking part\",\"pack_idle_deliver\":\"The set is delivering, but this battery is resting (0 W). If it stays like this while the set delivers less than asked, restart the set.\",\"pack_idle_charge\":\"The set is charging, but this battery is resting (0 W).\",\"pref_first\":\"first\",\"pref_after\":\"after\",\"pref_title\":\"Preferred set: delivers and charges first when one set is enough\",\"rank\":\"Order\",\"rank_v\":\"delivering {deliver} · charging {charge}\",\"group\":\"Circuit\",\"group_by_phase\":\"By phase\",\"group_hint_phase\":\"Are sets on the same phase on different circuits in the fuse box? Give sets on the same circuit the same letter, and sets on another circuit another letter. All on one circuit? Leave it at By phase: sets on the same phase share a 16 A circuit.\",\"group_hint_own\":\"Sets with letter {group} share one circuit; fill in its fuse in Settings (empty: 16 A). Sets on the same phase but another circuit get another letter.\",\"fuse_phase\":\"on {phase}\",\"fuse_group\":\"circuit {group}\",\"fuse_unknown\":\"sets without a phase\",\"fuse_all\":\"all sets together\",\"fuse_capped\":\"{sets}: together at most {w}, {a} A circuit {where}.\",\"fuse_capped_default\":\"{sets}: together at most {w}, {a} A circuit {where} (default; change per set or in Settings).\",\"switches_today_n\":\"{n} today\",\"switches_today_tip\":\"started charging: {charge} · started delivering: {deliver} · asked by ZEPHYR: {own}\",\"days_week_efficiency_meter\":\"efficiency {meter} (meter) · {set} (set)\",\"eff_title\":\"Efficiency per set\",\"eff_note\":\"This week. Meter: at the socket, stand-by included. Set: what the set reports itself, over the days its power sensor counted.\",\"eff_standby\":\"stand-by {w} W\",\"eff_together\":\"Together\",\"read_only_elsewhere\":\"Also in Zendure-HA (read only). Do not change settings of the set there. When Operation is no longer Off, ZEPHYR goes back to shadow.\",\"ceiling\":\"Charges up to about {w}\",\"ceiling_learned\":\"(learned)\",\"ceiling_limit\":\"(learned; limit {limit})\",\"ceiling_title\":\"This set charged no faster than about {w}, {n} times on {days} days, also when cool and well below full. Probably because of the number of batteries. ZEPHYR plans with it.\",\"breaker_limiting\":\"Breaker shared with {names} ({w}): sets charge at most {room} per phase.\",\"breaker_calm\":\"Breaker shared with {names} ({w}).\",\"breaker_stale\":\"Meter {name} gives no value: ZEPHYR counts 0 W.\",\"breaker_sensors\":\"other consumers on the circuit\",\"own\":{\"title\":\"Use and limits\",\"use\":\"Use this set\",\"use_on\":\"ZEPHYR drives this set and counts it.\",\"use_off\":\"Off: ZEPHYR does not drive or count this set, for example when you switch it off for the winter. What the set learned is kept.\",\"min_soc\":\"Own minimum\",\"max_soc\":\"Own maximum\",\"max_charge\":\"Charge max.\",\"max_deliver\":\"Deliver max.\",\"capacity_kwh\":\"Capacity\",\"general\":\"general {v} %\",\"as_set\":\"as the set\",\"auto\":\"auto {v}\",\"soc_help\":\"Stricter than the general limit; written to this set when ZEPHYR is live.\",\"firmware_range\":\"The set itself only knows 0–50 % and 70–100 %; ZEPHYR keeps this limit itself.\",\"err_range_min\":\"Between 5 and 90 %.\",\"err_above_general\":\"Above the general minimum ({min} %), or empty.\",\"err_range_max\":\"Between 50 and 100 %.\",\"err_below_general\":\"Below the general maximum ({max} %), or empty.\",\"err_gap\":\"At least 10 % above the minimum.\",\"err_range_w\":\"Between 0 and 10,000 W, or empty.\",\"err_range_kwh\":\"Between 0.1 and 100 kWh, or empty.\"},\"one_off\":\"{n} · 1 set off\",\"some_off\":\"{n} · {off} sets off\",\"acpv\":{\"title\":\"Inverter on the PV-IN AC port\",\"auto_found\":\"Automatic (found)\",\"auto_none\":\"Automatic (not seen)\",\"yes\":\"Yes\",\"no\":\"No\",\"help\":\"Only with an inverter on that port does ZEPHYR warn when the port is closed. Panels on the MPPT inputs do not count here.\"},\"planner_eta_set_days\":\", measured over the last {n} days\",\"planner_eta_set_day\":\", measured over the last day\",\"planner_eta_meter\":\", from the set's meter\",\"planner_eta_meter_days\":\", from the set's meter ({n} days)\",\"planner_eta_soc\":\", SOC correction over {n} days\",\"planner_eta_soc_one\":\", SOC correction over 1 day\",\"planner_eta_drain\":\"; self-use at rest {w} W apart\",\"planner_eta_title\":\"The planner counts charging and delivering apart, per power, over the last 14 days, and the self-use at rest apart. The 7-day efficiency above includes that self-use; that is why it is lower.\",\"days_cycles_n\":\"{n} cycles\",\"days_idle\":\"idle\",\"days_tile_charged\":\"solar {solar} · grid {grid}\",\"days_tile_eff\":\"Efficiency\",\"days_tile_eff_meter\":\"meter\",\"days_tile_price\":\"Charging from grid\",\"days_tile_price_sub\":\"avg. per kWh\",\"eff_power_off\":\"No efficiency (set) and stand-by: this set's power sensor is switched off.\",\"eff_power_open\":\"Open the sensor\",\"eff_power_wait\":\"No efficiency (set) and stand-by: too little data from the power sensor yet.\",\"eff_power_missing\":\"No efficiency (set) and stand-by: this set has no power sensor.\",\"planner_eta_meter_window\":\", from the meter: last {n} days ({kwh} kWh in)\",\"planner_eta_window\":\"Meter window: {from} to {to}.\",\"planner_eta_since\":\"Started again on {since}, after a change of the meter or the capacity.\",\"planner_eta_title_meter\":\"The planner uses the efficiency from the set's meter over the last days (at most 60), with the own use at rest apart. Sets without a meter count as measured at the set or with the default. The SOC counts only at the start and end of the window, at a quiet hour.\",\"eff_title_planner\":\"Efficiency\",\"planner_eta_label\":\"Planner (all sets)\",\"planner_eta_value\":\"charging {in} %, delivering {out} % (round trip {rte} %)\",\"planner_eta_manual\":\", filled in yourself\",\"planner_eta_default\":\", default (not enough measured yet)\",\"planner_eta_set_window\":\", measured at the sets: last {n} days ({kwh} kWh in)\",\"planner_eta_set_measured\":\", measured at the sets\",\"planner_eta_mixed\":\"; not all sets the same way\",\"planner_eta_window_all\":\"Window: {from} to {to}.\",\"planner_eta_title_manual\":\"The planner uses the efficiency you filled in at Planner → Round-trip efficiency, split evenly over charging and delivering. Empty it to have it measured again.\",\"planner_eta_title_set\":\"The planner uses the efficiency measured at the set itself: what it charged and delivered against what its SOC did, over the last days (at most 60). Without a meter that is the best measure; what the set reports per power overestimates the efficiency.\",\"planner_eta_title_default\":\"Not enough measured yet (at least a week and the battery twice through): the planner counts carefully with 85 % round trip. You can fill in an efficiency yourself at Planner → Round-trip efficiency.\",\"eff_meter\":\"{meter} (meter)\",\"eff_no_meter_pre\":\"no meter\",\"eff_set\":\"{set} (set)\",\"eff_set_n\":\"{set} (set, {n} sets)\",\"eff_set_few\":\"{set} (set, {n} of 7 days)\",\"eff_set_few_title\":\"Too little data: the power sensor of this set counted on only {n} of the 7 days. This figure does not count in Together.\",\"eff_together_meter\":\"{meter} (meter, {n} sets)\",\"days_explain_meter\":\"Cycles = delivered ÷ usable capacity ({usable} kWh between the limits). Efficiency: measured at the socket, with the meters of the sets.\",\"raise\":{\"line\":\"Set's charge limit: {w} (model: {model})\",\"short\":\"Raise\",\"button_one\":\"Raise the charge limit of {set} to {w}\",\"button_many\":\"Raise the sets' charge limit to the maximum\",\"title\":\"Raise the set's charge limit?\",\"confirm\":\"ZEPHYR sets the charge limit in the set itself to {w}. It stays there, also when you stop using ZEPHYR.\",\"confirm_many\":\"ZEPHYR sets the charge limit in each set itself to the model's maximum. It stays there, also when you stop using ZEPHYR.\",\"cancel\":\"Cancel\",\"go\":\"Raise\",\"done\":\"Charge limit raised: {sets}. ZEPHYR uses the new limit as soon as the set reports it.\",\"failed\":\"Did not work for {set}: {why}\",\"shadow\":\"ZEPHYR writes nothing in shadow mode; the set's charge limit stays as it is.\"}}"),
	settings: /* @__PURE__ */ JSON.parse("{\"title\":\"Settings\",\"groups\":{\"general\":\"General\",\"battery\":\"Battery and limits\",\"sources\":\"Sources\",\"tariffs\":\"Tariffs\",\"planner\":\"Planner\",\"corrections\":\"Large consumers\",\"testing\":\"Test phase\",\"vacation\":\"Vacation\",\"house\":\"Appliances\",\"about\":\"About ZEPHYR\",\"consumers\":\"Consumers\",\"experimental\":\"Experimental\"},\"default\":\"standard: {value}\",\"none\":\"empty\",\"yes\":\"on\",\"no\":\"off\",\"more\":\"More about {label}\",\"readonly\":\"Only an administrator can change settings.\",\"reload_note\":\"All changes in this group are saved together. ZEPHYR then restarts briefly.\",\"supplier_note\":\"With a supplier the amounts come from the tariff table ({source}). An empty field follows the table; fill in an amount of your own to override it.\",\"status\":{\"unset\":\"not set\",\"missing\":\"not found: {entities}\",\"ok\":\"working\",\"interval\":\"reports every {s} s\",\"slots\":\"{n} prices in the sensor\",\"unavailable\":\"unavailable\",\"climate\":\"{mode} · {action}\",\"no_step\":\"no measurement yet\",\"steps\":\"a step of {kwh} kWh every {every}\",\"no_prices\":\"This sensor has no prices for today/tomorrow; the planner cannot plan.\",\"supplier_all_in\":\"This is your supplier's all-in price. ZEPHYR needs the bare market price (Nord Pool, ENTSO-E or EnergyZero) and calculates your supplier's price itself. Choose a market source, and your supplier under Tariffs.\",\"supplier_no_price\":\"This supplier's integration has no sensor with the electricity price of now (in €/kWh). Choose a market source (Nord Pool, ENTSO-E or EnergyZero) and your supplier under Tariffs.\",\"nordpool_not_loaded\":\"HA's own Nord Pool is not loaded, so this sensor gives no prices. Most often the Nord Pool integration from HACS (same name) replaces it. Choose that HACS sensor, set up without VAT and surcharge, or remove the HACS version, restart HA and add Nord Pool again.\"},\"own\":\"Own tariffs\",\"options\":{\"single\":\"One sensor (import − export)\",\"import_export\":\"Two sensors (import and export)\",\"heat\":\"Heating\",\"cool\":\"Cooling\",\"dry\":\"Drying\",\"fan_only\":\"Fan\",\"heat_cool\":\"Heating/cooling\",\"auto\":\"Auto\",\"off\":\"Off\",\"curtail_off\":\"Off (exported, costs money)\",\"curtail_external\":\"Another system curtails\",\"curtail_zephyr\":\"ZEPHYR curtails\",\"indicative\":\"Indicative (show only)\",\"use\":\"Take into account\",\"low\":\"Low (careful)\",\"mid\":\"Middle\",\"1\":\"1 phase\",\"3\":\"3 phases\",\"23\":\"23:00–07:00 (most used)\",\"21\":\"21:00–07:00\",\"NL\":\"Netherlands\",\"BE\":\"Belgium\",\"VL\":\"Flanders\",\"WAL\":\"Wallonia\",\"BRU\":\"Brussels\",\"sensor\":\"Sensor (jeroen.nl)\",\"dyntarnl\":\"DynTarNL\",\"epex\":\"EpexPredictor\",\"ha\":\"As Home Assistant\",\"nl\":\"Nederlands\",\"en\":\"English\",\"holidays_nl\":\"Dutch public holidays\",\"workday\":\"Workday sensor\",\"caution_light\":\"Light (30 %)\",\"caution_careful\":\"Careful (60 %)\",\"cbs\":\"Average (CBS)\",\"own\":\"Own amounts\",\"yes\":\"Yes\",\"no\":\"No\"},\"fields\":{\"min_soc\":{\"label\":\"Minimum state of charge\",\"help\":\"Below this the battery stops delivering.\",\"more\":\"Default 10 %, as Zendure advises. Lower gives more usable energy, but the battery may then have trouble charging.\"},\"max_soc\":{\"label\":\"Maximum state of charge\",\"help\":\"Above this the battery stops charging.\",\"more\":\"Default 100 %: the whole battery is usable and the set reaches 100 % regularly by itself, which resets its SOC reading and balances the cells.\"},\"p1_source\":{\"label\":\"Grid measurement\",\"help\":\"One sensor with net power, or import and export separately.\",\"more\":\"The meter of your connection: a P1 dongle (HomeWizard, DSMR), CT clamps (Shelly 3EM, Zendure 3CT) or another kWh meter with power. Choose One sensor if your meter gives one power that goes negative when exporting (usually a P1 dongle such as HomeWizard, or CT clamps). Choose Import and export with two separate sensors (DSMR integration). The more often the meter reports, the better: DSMR 5 reports every second, DSMR 4 every 10 s. If the meter is silent for more than 10 s, ZEPHYR stops safely.\"},\"p1_entity\":{\"label\":\"Grid meter (net)\",\"help\":\"Grid power: + = import, − = export.\",\"more\":\"A power sensor in W or kW, positive when importing. For example Active power of a HomeWizard P1 meter, or Total power of a Shelly 3EM. Not the kWh counter.\"},\"p1_import_entity\":{\"label\":\"Grid meter import\",\"help\":\"Power from the grid.\",\"more\":\"For example Power consumption of the DSMR integration (in kW or W). ZEPHYR uses import − export.\"},\"p1_export_entity\":{\"label\":\"Grid meter export\",\"help\":\"Power to the grid.\",\"more\":\"For example Power production of the DSMR integration. Must belong to the same meter as the import sensor.\"},\"price_entity\":{\"label\":\"Price sensor\",\"help\":\"Choose the bare market price (without VAT and margin): Nord Pool, ENTSO-e or EnergyZero. Your supplier and its margin you choose under Tariffs.\",\"more\":\"For example the Nord Pool integration (Marketplace), HA's own Nord Pool integration, or the ENTSO-e integration (Marketplace; the sensor *Average electricity price*, with VAT 0 and no price template). Area NL, prices per quarter without taxes: ZEPHYR adds markup, tax and VAT itself. Tomorrow's prices arrive around 13:00. Without a price sensor ZEPHYR makes no plan and only keeps the meter at zero.\"},\"solar_forecast_entity\":{\"label\":\"Solar forecast\",\"help\":\"Solcast: pick one sensor (today or tomorrow); ZEPHYR finds the other days itself. With half-hour detail. Empty: the solar forecast of HA's Energy dashboard.\",\"more\":\"Recommended: Solcast (free for home use), most precise per half hour. Pick Forecast today or Forecast tomorrow; ZEPHYR adds the other day itself. Not Forecast remaining today (no half-hour detail). Leaving it empty works with any source in HA's Energy dashboard (Forecast.Solar, Open-Meteo …), per hour. Without a forecast the planner uses yesterday's yield.\"},\"cost_import_counters\":{\"label\":\"Import counters\",\"help\":\"The kWh counters of your smart meter (tariff 1 and 2).\",\"more\":\"Choose both kWh counters of your smart meter: Energy consumption (tarif 1) and (tarif 2). This is more precise than adding up power; for the cost log and savings.\"},\"cost_export_counters\":{\"label\":\"Export counters\",\"help\":\"The kWh counters for export (tariff 1 and 2).\",\"more\":\"Choose both export counters: Energy production (tarif 1) and (tarif 2). For the cost log.\"},\"tariff_supplier\":{\"label\":\"Energy supplier\",\"help\":\"Your supplier from the central tariff table, or own tariffs.\",\"more\":\"If your supplier is in the list, pick it: energy tax, VAT, margins and solar bonus come from the table and follow new tariffs. Every margin below can be overridden. If it is not in the list, pick Own tariffs and fill in your margins.\"},\"tariff_markup_import\":{\"label\":\"Import margin\",\"help\":\"On top of the market price, excl. VAT. Empty = the table.\",\"more\":\"What the supplier charges per kWh on top of the market price, excl. VAT. Empty: your supplier's value from the table (shown with source and date). With own tariffs: empty = 0.\"},\"tariff_markup_export\":{\"label\":\"Export margin\",\"help\":\"Added to the market price (negative = a fee), excl. VAT. Empty = the table.\",\"more\":\"What you get per exported kWh on top of the market price, excl. VAT. If your supplier keeps a fee, enter it negative, e.g. −0.02. Empty: the table's value.\"},\"tariff_markup_export_in_saldo\":{\"label\":\"Export margin within net metering\",\"help\":\"Until 2027, excl. VAT. Empty = the table.\",\"more\":\"What you get per exported kWh within net metering on top of the market price, excl. VAT. Usually the import margin (the supplier gives it back). Empty: the table's value, otherwise the import margin.\"},\"tariff_solar_bonus\":{\"label\":\"Solar bonus (%)\",\"help\":\"Your own percentage of your supplier's solar bonus, as on the bill. Empty = the table.\",\"more\":\"Only with a supplier that has a solar bonus (e.g. Frank Energie with Slim Terugleveren: about 15 %, not a fixed percentage). If your bill shows another percentage, fill it in here. Empty: the table's value.\"},\"tariff_contract_start\":{\"label\":\"Contract start date\",\"help\":\"Start of your dynamic contract at this address.\",\"more\":\"Your supplier gives the solar bonus over the first kWh of export per delivery year: 12 months from the start of your dynamic contract at this address. ZEPHYR counts your export from that day and calculates without the bonus once the cap is reached. Empty: ZEPHYR counts the bonus as if the cap has not been reached yet.\"},\"tariff_certificates_kwh\":{\"label\":\"Green power and CHP certificates\",\"help\":\"Your supplier's contribution per kWh, excl. VAT.\",\"more\":\"Flemish suppliers charge a contribution per kWh for green power and CHP certificates, usually around 1.5 c€/kWh (0.015 €/kWh). It is on the tariff card. Empty: the value from the tariff table.\"},\"tariff_fixed_import\":{\"label\":\"Fixed price for use\",\"help\":\"You pay a fixed energy price per kWh (no Belpex). Fill it in at Energy price per kWh.\",\"more\":\"With a fixed price for use ZEPHYR uses no Belpex for use (factor 0). Fill in your energy price per kWh at *Energy price per kWh*, excl. VAT as on the tariff sheet (a price with 6 % VAT divided by 1.06). Grid costs, levies and the capacity tariff of your grid area come from the tariff table. Your injection stays on Belpex: fill in the factor and the margin of your injection formula. Choose *Own margins* as the supplier, or a Flemish supplier, and fill in the amounts of your own contract.\"},\"tariff_factor\":{\"label\":\"Factor on Belpex (use)\",\"help\":\"Belgium: the factor on Belpex in your price formula for use, for example 1.05. Empty: the value in the tariff table.\",\"more\":\"Your price for use is factor × Belpex + import margin. With a fixed price for use the factor is 0.\"},\"tariff_factor_export\":{\"label\":\"Factor on Belpex (injection)\",\"help\":\"Belgium: the factor on Belpex in your injection formula, for example 0.95. Empty: the value in the tariff table.\",\"more\":\"Your injection price is factor × Belpex + export margin (a deduction is negative). Empty with *Own margins*: the same factor as for use.\"},\"tariff_fixed_per_day\":{\"label\":\"Fixed fee per day (€)\",\"help\":\"Belgium: your supplier's fixed fee per day, excl. VAT (the yearly amount divided by 365). Empty: the value in the tariff table.\",\"more\":\"The tariff sheet mostly gives it per year or per month: divide by 365, or by 30.4. Excl. VAT, or incl. VAT divided by 1.06.\"},\"tariff_fixed_month\":{\"label\":\"Fixed costs per month\",\"help\":\"Supply and network costs minus tax credit.\",\"more\":\"Fixed supply charge + grid operator charge − energy tax reduction, per month including VAT. On your annual bill or tariff sheet. Only for the cost log; does not change the plan.\"},\"tariff_advance_month\":{\"label\":\"Advance payment per month\",\"help\":\"Your monthly advance.\",\"more\":\"The amount you pay your energy supplier in advance every month, including VAT. Savings shows whether this month's bill is expected to come out lower or higher. Empty = no comparison.\"},\"plan_wear_cost\":{\"label\":\"Wear cost\",\"help\":\"Per kWh through the battery.\",\"more\":\"Default € 0.01 per kWh. Together with the cost per charge start this was the cheapest over a year in the backtest, wear included. The full wear is roughly the purchase price divided by what the battery delivers in its life (e.g. € 3,000 / 6,000 cycles / 10 kWh ≈ € 0.05). Higher = the battery only works at larger price differences.\"},\"plan_grid_charge_cost\":{\"label\":\"Grid charging threshold\",\"help\":\"Minimum gain per kWh to charge from the grid.\",\"more\":\"Default € 0.01. Charging from the grid only happens when it earns at least this much per kWh, after losses and wear. Higher = less often charging from the grid for a small gain.\"},\"plan_charge_start_cost\":{\"label\":\"Cost per charge start\",\"help\":\"Per start of charging from the grid.\",\"more\":\"Default € 0.01. Only counts in the planner's choice, not in the costs. A continuous charge block pays it once, separate blocks each again. Higher = fewer scattered charge blocks.\"},\"plan_allow_export\":{\"label\":\"Export surplus smartly\",\"help\":\"ZEPHYR may export power from the battery to the grid when that earns more than it costs later.\",\"more\":\"Two moments. When negative prices are coming, ZEPHYR exports the battery beforehand at the most expensive moments and charges it full during the negative prices. When the battery holds more than needed until the sun takes over (say 50 % while 20 % is enough), it exports the difference, only when the forecast is certain enough. It counts ± 15 % loss and wear. Since net metering ended (2027) it can pay on days with negative prices. Off by default.\"},\"plan_load_margin\":{\"label\":\"Consumption margin\",\"help\":\"Plan with more consumption than learned.\",\"more\":\"Default 0 %; 5–15 % if the battery runs empty too early on busy evenings. The planner then counts on that much more consumption than learned.\"},\"plan_buffer\":{\"label\":\"Buffer\",\"help\":\"Part of the battery the planner keeps free.\",\"more\":\"Default 0 %; e.g. 10 % if you want a reserve for unexpected consumption. The planner does not plan this part; the controller may use it when consumption turns out higher. The planner then refills it when that is cheap.\"},\"plan_buffer_release\":{\"label\":\"Use the buffer when a cheap refill comes within\",\"help\":\"Hours: when the battery can be refilled cheaply within this time, the plan may use the buffer. 0 = never.\",\"more\":\"Default 8 hours. On an expensive evening the battery then also delivers from the buffer, when it can be refilled within this time cheaply enough to pay off (after efficiency, wear and a € 0.05 margin). The plan refills the buffer afterwards. 0 = the buffer always stays.\"},\"vacation_when_away\":{\"label\":\"Vacation when nobody is home\",\"help\":\"On by itself after 24 hours with nobody home.\",\"more\":\"After 24 hours with nobody home (zone.home = 0) vacation turns on by itself: the planner then counts on low consumption. Off as soon as someone is back. Only works if phones with the HA app share their location.\"},\"vacation_calendar\":{\"label\":\"Vacation calendar\",\"help\":\"A calendar of your vacations: every event in it is vacation.\",\"more\":\"Choose a calendar with only your vacations (a local calendar, or one of Google or CalDAV). ZEPHYR reads the coming three weeks every 15 minutes: during an event vacation is on, and the planner already sees when you leave and when you are back, so it does not charge for days nobody is home and charges in time for the return.\"},\"workday_entity\":{\"label\":\"Workday sensor\",\"help\":\"Holidays count as weekend days.\",\"more\":\"Install the Workday integration (your country) and choose its sensor. Public holidays then count as weekend days in the consumption profile. Without a sensor Monday to Friday are workdays.\"},\"curtail_negative\":{\"label\":\"Surplus solar at a low or negative price\",\"help\":\"What happens to surplus solar when the export price is below zero (with ZEPHYR: below the threshold you choose below). Off: it is exported and costs money, the planner makes room in the battery first. Another system: an inverter limiter curtails it by itself. ZEPHYR: ZEPHYR blocks export of the sets' own panels and curtails the inverters below.\",\"more\":\"Since net metering ended (2027) the export price is often negative on sunny afternoons in spring and summer. Choose ZEPHYR if your inverter can be limited via HA (e.g. SolarEdge via Modbus), Other system if something else already does it.\"},\"solar_energy_entities\":{\"label\":\"Solar counters\",\"help\":\"Increasing kWh counters of your inverters, summed.\",\"more\":\"The increasing kWh counters of your inverters, e.g. Lifetime energy of SolarEdge; several (an inverter plus micro-inverters) are summed. The same as under Solar panels in the Energy dashboard. Used for the house consumption, the cost log and correcting the solar forecast. When one counter is briefly unknown, ZEPHYR skips that reading.\"},\"solar_power_entities\":{\"label\":\"Solar panel power\",\"help\":\"Power sensors (W) of inverters, added up.\",\"more\":\"Power in W of inverters not connected to a Zendure set, e.g. AC power of SolarEdge; several are added up. Not the PV of the Zendure set itself: ZEPHYR already reads that. An inverter on the PV-IN AC port of a SolarFlow Mix does belong here: the set only passes its power through. Empty: ZEPHYR estimates it from the solar counter (coarser, lags behind).\"},\"curtail_in_shadow\":{\"label\":\"Curtail also in shadow mode\",\"help\":\"Off: in shadow mode ZEPHYR only calculates curtailing and writes nothing to the inverter.\",\"more\":\"Turn on when another system controls the battery and ZEPHYR only curtails the inverter. Above the threshold ZEPHYR leaves the inverter alone: it only sets its own limit back to 100 %, and switches the switch only when the price turns.\"},\"calibration_days\":{\"label\":\"Calibration after days\",\"help\":\"After this many days without 100 % the planner charges the battery full and lets the set calibrate.\",\"more\":\"Default 21 days; 0 = off. The longer the battery has not been full, the further the packs drift apart. From half of these days the planner looks for a cheap moment or sun to charge to full; on the last day it must.\"},\"price_forecast_entity\":{\"label\":\"Sensor with the price forecast\",\"help\":\"Optional: a sensor of jeroen.nl or DynTarNL, to look past the known prices.\",\"more\":\"Install ha-jeroen-nl (with your own jeroen.nl API key) or DynTarNL (no key), both from the Marketplace, and choose a sensor of that integration here. With a DynTarNL sensor the planner uses DynTarNL's forecast. ZEPHYR itself never fetches anything from jeroen.nl or DynTarNL. Only forecast quarters after the last known price are used; the known prices always lead. With both integrations installed, ZEPHYR keeps track of which forecast was better (Diagnosis).\"},\"price_forecast_source\":{\"label\":\"Price forecast source\",\"help\":\"Where the forecast beyond the known prices comes from: a sensor (jeroen.nl), DynTarNL or EpexPredictor.\",\"more\":\"Sensor: pick a sensor with a forecast below, such as the one of ha-jeroen-nl (with your own API key; NL or EN, the name does not matter). DynTarNL: ZEPHYR asks the DynTarNL integration every hour (no key); no sensor to pick. EpexPredictor: ZEPHYR fetches the free public forecast every 6 hours (nothing to install, no guarantee). The list shows per source how far ahead it looks and, after a few days, how well it forecast for you.\"},\"price_forecast_mode\":{\"label\":\"Use in the plan\",\"help\":\"Indicative: the plan stays the same. Take into account: the planner plans with the forecast.\",\"more\":\"Indicative: the diagnostics compare the plan with and without the forecast. Take into account: the planner also looks at the forecast days (by default: the day after the known prices, so after about 13:00 the day after tomorrow). The level of the forecast can be off, the trend is usually clear; with the value Low the planner stays careful. Blocks on forecast quarters stay indicative and do not count in the totals. The stored forecasts give a backtest after about 6 weeks.\"},\"price_forecast_days\":{\"label\":\"Forecast days\",\"help\":\"How many days past the last known price.\",\"more\":\"Default 1: before about 13:00 the forecast stands in for tomorrow; after that it adds the day after tomorrow. 0 = only store the forecast for the quality figures.\"},\"price_forecast_value\":{\"label\":\"Value from the band\",\"help\":\"Low is careful: no charging on an optimistic guess.\",\"more\":\"jeroen.nl gives an 80 % band (p10–p90). Low uses p10 for buying and export, so the planner does not charge for, or hold energy for, a peak that may not come. Middle uses the expected value. Without a band the expected value applies.\"},\"price_forecast_anchor\":{\"label\":\"Align with known prices\",\"help\":\"The forecast at the level of the last real prices.\",\"more\":\"A forecast from yesterday can be a day too high or too low. ZEPHYR measures the difference between the last 6 hours of real prices and what the forecast said for those hours, and shifts the forecast by it: the full difference at the first unknown quarter, nothing after 24 hours. So there is no step at midnight. Off: ZEPHYR only measures whether it would help (diagnostics: mean_error_anchored).\"},\"price_forecast_epex\":{\"label\":\"Measure EpexPredictor\",\"help\":\"An extra price forecast, measured only.\",\"more\":\"EpexPredictor is an open-source forecast of the EPEX price from weather, wind and sun (github.com/b3nn0/EpexPredictor). On: ZEPHYR asks its free public service every 6 hours and keeps one run a day. Diagnose shows it next to jeroen.nl and DynTarNL, measured on the same quarters. The planner does not use it. After 14 days you see which source works best. The service gives no guarantee and may stop.\"},\"p1_l1_entity\":{\"label\":\"Power phase L1\",\"help\":\"Optional: power on phase L1. With two grid meter sensors, the import on L1.\",\"more\":\"Only for the diagnostics (what the grid does per phase while sets switch) and later to recognise the phase of each set. For example Power consumption phase L1 of the DSMR integration, or Active power L1 of a HomeWizard meter.\"},\"p1_l1_export_entity\":{\"label\":\"Export phase L1\",\"help\":\"Optional: power to the grid on phase L1.\",\"more\":\"Belongs with the import sensor of the same phase, for example Power production phase L1 of the DSMR integration.\"},\"p1_l2_entity\":{\"label\":\"Power phase L2\",\"help\":\"Optional: power on phase L2. With two grid meter sensors, the import on L2.\",\"more\":\"Only for the diagnostics (what the grid does per phase while sets switch) and later to recognise the phase of each set. For example Power consumption phase L1 of the DSMR integration, or Active power L1 of a HomeWizard meter.\"},\"p1_l2_export_entity\":{\"label\":\"Export phase L2\",\"help\":\"Optional: power to the grid on phase L2.\",\"more\":\"Belongs with the import sensor of the same phase, for example Power production phase L1 of the DSMR integration.\"},\"p1_l3_entity\":{\"label\":\"Power phase L3\",\"help\":\"Optional: power on phase L3. With two grid meter sensors, the import on L3.\",\"more\":\"Only for the diagnostics (what the grid does per phase while sets switch) and later to recognise the phase of each set. For example Power consumption phase L1 of the DSMR integration, or Active power L1 of a HomeWizard meter.\"},\"p1_l3_export_entity\":{\"label\":\"Export phase L3\",\"help\":\"Optional: power to the grid on phase L3.\",\"more\":\"Belongs with the import sensor of the same phase, for example Power production phase L1 of the DSMR integration.\"},\"grid_phases\":{\"label\":\"Grid connection\",\"help\":\"How many phases your grid connection has.\",\"more\":\"On the meter or in the meter cupboard: 1×35 A is 1 phase, 3×25 A is 3 phases. With 3 phases you can choose a sensor per phase; ZEPHYR uses them for the diagnostics and later to recognise the phase of each set.\"},\"target_grid_deliver\":{\"label\":\"Grid target while delivering\",\"help\":\"What the battery aims for while it delivers. A small positive number keeps your meter on the import side.\",\"more\":\"Default +5 W. See also the explanation under Grid target.\"},\"target_grid_charge\":{\"label\":\"Grid target while charging\",\"help\":\"What the battery aims for while it charges from solar. Negative = a little export, so no grid power goes into the battery.\",\"more\":\"Default −30 W. Above 0 the battery charges that many watts from the grid.\"},\"max_charge_power\":{\"label\":\"Max charging power (total)\",\"help\":\"All sets together, in W. Empty = automatic: the sum of what the sets report.\",\"more\":\"Handy to stay below a group or main fuse. ZEPHYR shares this total over the sets; each set keeps its own maximum. Also an entity (0 = automatic), so an automation can change it.\"},\"max_deliver_power\":{\"label\":\"Max delivering power (total)\",\"help\":\"All sets together, in W. Empty = automatic: the sum of what the sets report.\",\"more\":\"ZEPHYR shares this total over the sets; each set keeps its own maximum. Also an entity (0 = automatic).\"},\"solar_start_power\":{\"label\":\"Start threshold\",\"help\":\"Average surplus before charging begins.\",\"more\":\"Average surplus over the start window before charging begins. Default 250 W. 0 = start as soon as the surplus is above the minimum power.\"},\"solar_start_window\":{\"label\":\"Start window\",\"help\":\"Over how many seconds the surplus is averaged.\",\"more\":\"Over how many seconds the surplus is averaged. Default 30 s. Longer = calmer, but a later start in a short sunny spell.\"},\"solar_stop_delay\":{\"label\":\"Stop delay\",\"help\":\"How long you import more than 50 W before charging stops.\",\"more\":\"How long you import more than 50 W before charging stops. A short dip puts charging at the minimum instead of off. Default 30 s. 0 = stop at once.\"},\"solar_min_on\":{\"label\":\"Minimum on-time\",\"help\":\"After a start the battery keeps charging at least this long.\",\"more\":\"After a start the battery keeps charging at least this long (at the minimum). Full or a change in the plan does stop it. Default 5 min. 0 = off.\"},\"main_fuse\":{\"label\":\"Main fuse\",\"help\":\"Amps per phase of your main fuse. Empty = by your connection: 35 A on one phase, 25 A on three.\",\"more\":\"On the meter or in the meter cupboard; in the Netherlands usually 1 × 35 A or 3 × 25 A. Only while charging from the grid (plan L or fast charging): ZEPHYR keeps the current per phase below main fuse × margin. If the house stays above it for more than 5 s, the battery charges less; after 60 s of calm it goes back up step by step. ZEPHYR only lowers its own charging; what the house draws itself, it cannot limit.\"},\"fuse_margin\":{\"label\":\"Margin on the fuse\",\"help\":\"How much of the main fuse ZEPHYR may use while charging from the grid.\",\"more\":\"Default 90 %. With 35 A that is 31.5 A, about 7.25 kW on one phase. Only while charging from the grid.\"},\"max_grid_import\":{\"label\":\"Maximum grid import\",\"help\":\"Optional, in W: the total import ZEPHYR does not exceed while charging from the grid. Empty = no limit.\",\"more\":\"While charging from the grid ZEPHYR keeps the total import (house + battery) below this value by charging less. ZEPHYR only lowers its own charging: what the house or a charge point draws itself, it cannot limit. The main fuse is always guarded (empty = 35 A on one phase, 25 A on three, × the margin); the lowest limit counts. With a capacity tariff this keeps the battery from raising your peak; it does not lower the peak. Example: 1 × 35 A ≈ 7,000 W with margin; if your car charges at 7.4 kW, fill in e.g. 7,000 W.\"},\"swap_kwh\":{\"label\":\"Minimum difference to swap\",\"help\":\"A set that is idle takes over only when it holds this many kWh more (delivering) or less (charging), and differs at least 5 percentage points. This avoids swapping all the time: every swap is a start. Not for the preferred set.\",\"more\":\"Example: two sets of 1.92 kWh. Set A delivers at 50 % (0.96 kWh), set B is idle at 72 % (1.38 kWh): 0.42 kWh and 22 points apart, B takes over. At 65 % (0.08 kWh apart) nothing happens yet. With 0.4 kWh, three sets of 1.92 kWh at 200 W night use swap about 3 times a night instead of ~19. 0 = only the 5 points.\"},\"group_fuse\":{\"label\":\"Circuit of the sets\",\"help\":\"Empty: one 16 A circuit per phase (sets on different phases never share a circuit). Filled in without a group per set: all sets together on one circuit of that many A.\",\"more\":\"When you give the sets a group (A–D) under Sets, the sets in the same group share its fuse, and this number is the fuse of each group. Sets with an unknown phase count as one group. Per group the sets together charge and deliver no more than circuit × 230 V × margin (16 A: about 3.7 kW at 100 %).\"},\"group_l1_current_entity\":{\"label\":\"Current L1 of the sets' circuit\",\"help\":\"A current sensor on L1 of the sets' own breaker; what is not the sets lowers what they may charge.\",\"more\":\"The breaker the sets share with, for example, the charge point. ZEPHYR takes the AC power of the sets on that phase off what the sensor measures; the rest is another consumer, and the sets give it room. Sets with an unknown phase are not taken off (careful). Only with *Circuit of the sets* filled in.\"},\"group_l2_current_entity\":{\"label\":\"Current L2 of the sets' circuit\",\"help\":\"A current sensor on L2 of the sets' own breaker; what is not the sets lowers what they may charge.\",\"more\":\"The breaker the sets share with, for example, the charge point. ZEPHYR takes the AC power of the sets on that phase off what the sensor measures; the rest is another consumer, and the sets give it room. Sets with an unknown phase are not taken off (careful). Only with *Circuit of the sets* filled in.\"},\"group_l3_current_entity\":{\"label\":\"Current L3 of the sets' circuit\",\"help\":\"A current sensor on L3 of the sets' own breaker; what is not the sets lowers what they may charge.\",\"more\":\"The breaker the sets share with, for example, the charge point. ZEPHYR takes the AC power of the sets on that phase off what the sensor measures; the rest is another consumer, and the sets give it room. Sets with an unknown phase are not taken off (careful). Only with *Circuit of the sets* filled in.\"},\"p1_l1_current_entity\":{\"label\":\"Current phase L1\",\"help\":\"Optional: the current (A) on phase L1, e.g. Current phase 1 of the HomeWizard P1.\",\"more\":\"The most accurate for guarding the main fuse. Without a current sensor ZEPHYR uses power ÷ voltage.\"},\"p1_l2_current_entity\":{\"label\":\"Current phase L2\",\"help\":\"Optional: the current (A) on phase L2.\",\"more\":\"See Current phase L1.\"},\"p1_l3_current_entity\":{\"label\":\"Current phase L3\",\"help\":\"Optional: the current (A) on phase L3.\",\"more\":\"See Current phase L1.\"},\"p1_l1_voltage_entity\":{\"label\":\"Voltage phase L1\",\"help\":\"Optional: the voltage (V) on phase L1.\",\"more\":\"Without a current sensor ZEPHYR uses power ÷ this voltage; without a voltage 230 V.\"},\"p1_l2_voltage_entity\":{\"label\":\"Voltage phase L2\",\"help\":\"Optional: the voltage (V) on phase L2.\",\"more\":\"See Voltage phase L1.\"},\"p1_l3_voltage_entity\":{\"label\":\"Voltage phase L3\",\"help\":\"Optional: the voltage (V) on phase L3.\",\"more\":\"See Voltage phase L1.\"},\"tariff_fixed_supply\":{\"label\":\"Supply rate (incl. VAT)\",\"help\":\"Per kWh, as on your tariff sheet (normal or single rate), without energy tax.\",\"more\":\"Fill in the amounts per kWh from your contract or tariff sheet. The supply rate is without energy tax; ZEPHYR adds it itself (from the tariff table, including the change of 2027). ZEPHYR takes the VAT out with the rate of that day.\"},\"tariff_fixed_supply_offpeak\":{\"label\":\"Off-peak rate (incl. VAT)\",\"help\":\"Optional: per kWh in off-peak hours. Empty = single rate.\",\"more\":\"Off-peak hours: see the field Off-peak hours.\"},\"tariff_offpeak_from\":{\"label\":\"Off-peak hours\",\"help\":\"When the off-peak rate applies on weekdays; the weekend is always off-peak.\",\"more\":\"Most grid operators: 23:00–07:00. Some suppliers use 21:00–07:00. Set public holidays below.\"},\"tariff_offpeak_holidays\":{\"label\":\"Public holidays\",\"help\":\"Whether the off-peak rate also applies all day on public holidays.\",\"more\":\"Not with most grid operators. If your meter is off-peak on holidays, choose the Dutch holidays (New Year, Easter Monday, King's Day, Ascension Day, Whit Monday, Christmas Day and Boxing Day) or your Workday sensor.\"},\"tariff_workday_entity\":{\"label\":\"Workday sensor\",\"help\":\"Only with Public holidays → Workday sensor: the sensor of the Workday integration. A day that is no workday counts as off-peak all day.\",\"more\":\"ZEPHYR asks it every hour for today and the days the plan looks ahead.\"},\"tariff_fixed_feed_in\":{\"label\":\"Feed-in compensation\",\"help\":\"What you receive per exported kWh. Empty = not known yet.\",\"more\":\"Without it ZEPHYR counts export at € 0 and asks for it. No VAT is added.\"},\"tariff_fixed_feed_in_cost\":{\"label\":\"Export costs (incl. VAT)\",\"help\":\"Optional: costs per exported kWh. Empty = 0.\",\"more\":\"If your supplier charges export costs as a fixed amount per month or per bracket, leave this field empty.\"},\"tariff_battery_tax_relief\":{\"label\":\"Supplier corrects the double energy tax\",\"help\":\"Automatic (what is known of your supplier), yes or no.\",\"more\":\"From 2027 suppliers may pay back the energy tax on grid power that your battery charges and later exports. Almost always with a condition: the battery linked at the supplier, steered by the supplier, or the supplier's own battery. ZEPHYR steers your battery itself, so you usually do not get the correction then. Choose Yes only if your supplier settles it for you. ZEPHYR then shows the expected refund separately on Savings; it does not count in the cost per quarter, as your supplier settles afterwards.\"},\"compare_fixed_source\":{\"label\":\"Compare with a fixed contract\",\"help\":\"The CBS average, your own amounts, or off.\",\"more\":\"Savings and the energy bill show what a fixed contract would have cost, and the difference with what you really paid. Average (CBS): the average supply rate for consumers of that month (fixed and variable contracts together, no off-peak rate, no export compensation and no export costs), with your own fixed costs. Own amounts: fill in the contract below. ZEPHYR prices the fixed contract over your power without the battery: with a fixed price, trading with the battery earns nothing.\"},\"compare_fixed_supply\":{\"label\":\"Compare with fixed: supply rate (incl. VAT, without energy tax)\",\"help\":\"Per kWh, as on the tariff sheet: with VAT, without energy tax. Empty = no comparison.\",\"more\":\"Many tariff sheets list the supply rate apart from the energy tax; take the amount without energy tax, as ZEPHYR adds it itself (like VAT). If there is only a total with energy tax, subtract it. Dutch tariffs and a dynamic contract only.\"},\"compare_fixed_supply_offpeak\":{\"label\":\"Compare with fixed: off-peak rate (incl. VAT)\",\"help\":\"Optional: per kWh in off-peak hours. Empty = single rate.\",\"more\":\"Off-peak: weekdays 23:00 to 07:00 and the whole weekend.\"},\"compare_fixed_feed_in\":{\"label\":\"Compare with fixed: export compensation\",\"help\":\"Optional: per exported kWh, as you receive it. Empty = 0.\",\"more\":\"This compensation is for everything you export. Until 2027, with net metering, it was only for what you exported above your use.\"},\"compare_fixed_feed_in_cost\":{\"label\":\"Compare with fixed: export costs (incl. VAT)\",\"help\":\"Optional: costs per exported kWh. Empty = 0.\",\"more\":\"From 2027 many fixed contracts charge export costs per kWh.\"},\"compare_fixed_month\":{\"label\":\"Compare with fixed: fixed costs per month\",\"help\":\"Optional: that contract's fixed costs per month. Empty = the same as yours.\",\"more\":\"Grid costs and the energy tax reduction are the same for every contract; fill in the total as for your own fixed costs, with the other contract's standing charge.\"},\"min_power_deliver\":{\"label\":\"Smallest delivering power\",\"help\":\"Optional, in W: below this the set stops delivering. Empty = the standard of the model.\",\"more\":\"A set delivers stably only above a certain power. Below it ZEPHYR stops the set instead of hovering. The standard comes from the model (2400 AC+: 50 W delivering, 100 W charging; unknown: 100 W). Lower than the floor of the model is refused.\"},\"min_power_charge\":{\"label\":\"Smallest charging power\",\"help\":\"Optional, in W: below this the set stops charging. Empty = the standard of the model.\",\"more\":\"Charging often needs more than delivering before it runs stably. The standard comes from the model (2400 AC+: 100 W). Lower than the floor of the model is refused.\"},\"min_power_restart_margin\":{\"label\":\"Restart margin\",\"help\":\"In W: after a stop the demand must be this much above the smallest power before the set starts again.\",\"more\":\"Prevents switching on and off around the smallest power. With 100 W smallest power and 50 W margin the set starts again at 150 W. 0 = no margin.\"},\"all_sets_active\":{\"label\":\"Let all sets work together\",\"help\":\"Off: one set does the work and the next joins only when it is close to its maximum. On: all sets share the work as soon as there is enough demand to give each set its smallest power.\",\"more\":\"Example with three sets, each with a smallest power of 50 W and a maximum of 800 W. Off: at 500 W one set delivers everything; only around 680 W (85 % of 800 W) does the second start, from cold (about 17 s for an 800 Plus). On: from 150 W all three work (50 W or more each), at 120 W two, below 100 W one. The upside: a peak, such as a kettle, is met at once, without waiting for a set to start. The downside: the sets run at low power more often, with a lower efficiency. With a preferred set or equal power set, this option goes first: all sets work together.\"},\"equal_power\":{\"label\":\"Equal power per set\",\"help\":\"More sets: every working set gets the same power. Equal, but never above a set's maximum: what one set cannot take goes to the other.\",\"more\":\"Normally the share follows each set's capacity and state of charge, so the sets stay level. With equal power each set gets the same; they drift apart until one reaches its limit. Example: 2000 W delivering with an 800 Plus (max 800 W) and a 1600 (max 1600 W): equal would be 1000 + 1000, it becomes 800 + 1200. Without this option the share follows capacity and state of charge (at 1000 W and equal state of charge about 330 W for the 1.92 kWh and 670 W for the 3.84 kWh).\"},\"switch_count_threshold\":{\"label\":\"Switch count threshold\",\"help\":\"In W: from this AC power the set counts as charging or delivering for the switch count.\",\"more\":\"Only for counting, not for control. A new mode counts once it holds 10 s; back to rest does not count. With solar panels on the set, a little sun to the house counts as delivering too: raise the threshold if that counts too often.\"},\"tariff_country\":{\"label\":\"Country\",\"help\":\"The country you live in.\",\"more\":\"ZEPHYR only lists suppliers of this country. Empty: the country of the chosen supplier, else the country of Home Assistant (NL when it is neither NL nor BE).\"},\"tariff_region\":{\"label\":\"Region\",\"help\":\"Flanders, Wallonia or Brussels.\",\"more\":\"In Belgium grid tariffs and levies differ per region. Only Flanders has a capacity tariff for now.\"},\"tariff_grid_area\":{\"label\":\"Grid area\",\"help\":\"Your grid operator area.\",\"more\":\"The grid area sets the network tariffs and, in Flanders, the capacity tariff (€ per kW of your average monthly peak).\"},\"peak_shaving\":{\"label\":\"Shave the quarter peak\",\"help\":\"Keeps your quarter import under the target peak (capacity tariff).\",\"more\":\"Flanders bills the average of your last 12 monthly peaks; a monthly peak is your highest average import over one quarter of an hour, at least 2.5 kW. ZEPHYR counts the running quarter and lets the battery deliver more, or charge less from the grid, as soon as the quarter would end above the target. Charging from the grid always stays under the target. Only in Belgium, Flanders.\"},\"peak_target_kw\":{\"label\":\"Target peak\",\"help\":\"Empty: the month peak so far.\",\"more\":\"Automatic (empty): the highest of 2.5 kW and the peak of this month so far. ZEPHYR then only avoids a new, higher monthly peak. A fixed target (e.g. 3.5 kW) holds the whole month; lower than 2.5 kW brings nothing.\"},\"peak_reserve_kwh\":{\"label\":\"Reserve for peaks\",\"help\":\"Empty: 2 kWh per set.\",\"more\":\"For quarter peaks only: normal delivering stops at this charge (on top of the minimum and the buffer); only shaving a peak may deliver from it, down to the minimum. In Dynamic Forecasting the planner refills the reserve at cheap moments; in Zero on the meter ZEPHYR refills it from the grid at night (01:00–06:00) when the battery is below it, always under the target peak; that refill does not look at the price. Automatic (empty): 2 kWh per set, at most 30 % of the usable charge (backtested on Flemish meter data). 0 = no reserve; the planner then weighs a new monthly peak in euros only.\"},\"peak_month_entity\":{\"label\":\"Month peak of the meter\",\"help\":\"Optional: the meter's peak of this month.\",\"more\":\"A Belgian meter reports the peak of this month (1-0:1.6.0); DSMR and HomeWizard show it as a sensor. ZEPHYR then starts from the meter's peak, also after a restart. Without it ZEPHYR counts the peak itself.\"},\"preferred_set\":{\"label\":\"Preferred set\",\"help\":\"This set does the work when one set is enough: it delivers first and charges first. When it is empty, full or at its maximum, the next one takes over. None = by state of charge (emptiest charges first, fullest delivers first).\",\"more\":\"Above the preferred set's power, the next set joins within a few seconds. The preference goes before the measured efficiency. A set coming back after empty, full or calibrating takes over only with some margin, so the sets do not keep swapping (every swap is a start). Example: 1600 AC+ (preferred) and 800 Plus, 350 W at night: the 1600 delivers alone until it reaches its minimum; then the 800 Plus takes over. 900 W of sun in the day: the 1600 charges alone; above 1600 W the 800 Plus joins within a few seconds.\"},\"price_all_in\":{\"label\":\"This source is already all-in\",\"help\":\"On: the price sensor already includes VAT, energy tax and markup. ZEPHYR converts it back to the market price and counts nothing twice.\",\"more\":\"Only for a Nord Pool or ENTSO-E sensor that already includes VAT or a markup. A bare sensor is better (VAT 0, additional costs 0). With this option ZEPHYR converts the price back with your supplier's tariff table: the import price is then exactly the sensor price. If the markup in your sensor differs from your supplier's, the export price differs slightly. Not for your supplier's own sensor (Tibber, Zonneplan …): choose your supplier under Tariffs.\"},\"solar_shed_entities\":{\"label\":\"Solar panels on the shed\",\"help\":\"The inverters whose panels lie on the shed; the rest lie on the roof.\",\"more\":\"Choose this per inverter in the list Solar power: Roof or Shed. The house picture then shows the power in the right place. Panels on the Zendure set itself are always shown at the shed.\"},\"curtail_below\":{\"label\":\"Curtail from export price\",\"help\":\"Also curtail surplus solar when exporting earns less than this (all-in, in cents per kWh). 0 = only at a negative price.\",\"more\":\"For example 1.0 ct: ZEPHYR curtails as soon as exporting earns less than a cent per kWh; with a fixed compensation of a few tenths of a cent, always. The battery comes first: ZEPHYR leaves room for what the sets can still charge and only curtails what they cannot take. The sets' own solar panels do not export then either. The planner counts curtailed solar below this price as worth nothing.\"},\"curtail_switch_off\":{\"label\":\"Inverters may be switched off\",\"help\":\"If there is still a surplus at a negative price (or below the threshold) while the inverters are at their lowest setting, ZEPHYR switches them off one by one (with their switch, if you chose one), the largest last. After switching on again it takes a few minutes before an inverter delivers again.\",\"more\":\"Whether you have 1 or 4 inverters: this is one knob for all. At least 5 minutes between two changes per inverter.\"},\"ha_notifications\":{\"label\":\"Notifications in Home Assistant\",\"help\":\"On: ZEPHYR puts a notification in HA. Off: only in ZEPHYR.\",\"more\":\"This is about ZEPHYR's notifications in HA's notification list. Repairs (Settings → System → Repairs) always stay: they need you to act. Everything stays visible in the panel.\"},\"ui_language\":{\"label\":\"Language\",\"help\":\"The language in ZEPHYR.\",\"more\":\"As Home Assistant follows the language of your HA profile. Home Assistant translates entity names, the options under Configure and repairs itself; those always follow the language of your profile. Date and number formats stay those of Home Assistant.\"},\"house_temperature\":{\"label\":\"House on the outdoor temperature\",\"help\":\"Learn from the house use how much more it uses on a cold (or hot) day, without a meter on the heat pump.\",\"more\":\"For a heat pump or electric heating without its own energy counter. ZEPHYR compares the house use per day (without the consumers it already counts apart) with the degree days of the outdoor temperature. Only when there is a clear relation (at least 10 days, enough difference in temperature) it corrects the plan with the weather forecast: tomorrow colder than this week means more use. The weather entity is the one of the consumers. Has the heat pump an energy counter of its own? Then use *On outdoor temperature* at that consumer instead: that is more precise.\"},\"house_heating_limit_c\":{\"label\":\"Heating limit of the house\",\"help\":\"Below this outdoor temperature the house heats.\",\"more\":\"Default 16 °C. The degree days count from here: at 6 °C a day has 10 degree days.\"},\"house_cooling_limit_c\":{\"label\":\"Cooling limit of the house\",\"help\":\"Above this outdoor temperature the house cools.\",\"more\":\"Default 22 °C. The cooling degree days count from here.\"},\"ac_pv_outlet\":{\"label\":\"Trial: pass AC solar through (Mix, or an inverter on the off-grid socket)\",\"help\":\"SolarFlow Mix with an inverter on its PV-IN AC port: never idle at 0 W while sun is expected (it charges 150 W, so the solar can get into the battery), and with a full battery the solar passes to the house and the grid. A set with an inverter on its off-grid socket (2400 AC+): with a full battery that solar passes to the house and the grid.\",\"more\":\"Measured: a Mix with both limits at 0 W lets no solar of its AC port through, and when full it caps its own solar at what it delivers. With this trial a stopped Mix charges 150 W while the plan expects sun; when the AC solar then stays below 50 W for 2 minutes, that came from the grid and the trial waits 15 minutes. When full the Mix delivers at least the AC solar of the last minutes (not at a negative price with curtailing on). Everything it does is in the log. A 2400 AC+ with an inverter on its off-grid socket charges that solar by itself; with this trial, with a full battery it delivers at least what that inverter gave in the last minutes (and 150 W to get it going), so the solar is not lost.\"},\"planner_rte\":{\"label\":\"Round-trip efficiency\",\"help\":\"Empty: measured by ZEPHYR.\",\"more\":\"What comes out of a kWh that goes into the battery (charging × delivering). Filled in, the planner always uses it, split evenly over charging and delivering. Empty: per set from the set's meter, else measured at the set itself over its SOC (at least a week), else carefully 85 %. What the sets report per power overestimates the efficiency and does not count.\"},\"exp_payback\":{\"label\":\"Show the payback time\",\"help\":\"Shows on Savings how long it takes to earn the battery back.\",\"more\":\"Experimental: the prognosis rests first on your export of the past year, and after 60 days on the measured savings.\"},\"battery_purchase_eur\":{\"label\":\"Battery purchase price\",\"help\":\"What the battery cost, including VAT.\",\"more\":\"Without a purchase price ZEPHYR shows no payback time.\"},\"battery_start_date\":{\"label\":\"Start date\",\"help\":\"When the battery came into use. Empty: the first day in the cost log.\",\"more\":\"Fill it in if the battery was in use before ZEPHYR.\"},\"solar_correction\":{\"label\":\"Correct the solar forecast\",\"help\":\"Plan with ZEPHYR's correction of the forecast, learned from your own production.\",\"more\":\"ZEPHYR learns the most your panels ever gave per hour and week (shade, orientation, an inverter that clips) and how far the forecast was off per month and hour, from Home Assistant's statistics and its own record. It cuts and corrects the forecast with that; the weather itself it does not forecast better. Diagnose shows the forecast and the correction side by side, also while this is off.\"},\"solar_caution\":{\"label\":\"Careful solar forecast\",\"help\":\"Plan with less solar than forecast, so the battery is not left too empty at night.\",\"more\":\"ZEPHYR plans with solar part of the way from the forecast down to its lower bound (10 %): light 30 %, careful 60 %. When the sun disappoints, enough was charged at night; when it does better, the extra goes into the battery or to the grid. Only with a source that gives a lower bound, such as Solcast; without one nothing changes. With the correction of the solar forecast on, the careful step comes after it.\"}},\"restarting\":\"ZEPHYR is restarting with the new settings…\",\"pending\":\"{n} changes not saved yet · ZEPHYR restarts briefly\",\"pending_one\":\"1 change not saved yet · ZEPHYR restarts briefly\",\"cancel\":\"Cancel\",\"save_restart\":\"Save and restart\",\"saving\":\"Saving…\",\"saved\":\"saved\",\"not_saved\":\"not saved\",\"reset\":\"Restore standard\",\"clear\":\"Clear\",\"remove\":\"Remove\",\"choose_entity\":\"Choose or type an entity\",\"actions\":{\"heating\":\"running\",\"cooling\":\"running\",\"drying\":\"running\",\"fan\":\"running\",\"preheating\":\"running\",\"defrosting\":\"defrosting\",\"idle\":\"idle\",\"off\":\"off\"},\"errors\":{\"out_of_range\":\"Outside the limits.\",\"off_step\":\"Does not fit the step size.\",\"draft_refused\":\"Not saved. {fields}\",\"not_a_number\":\"Not a number.\",\"not_a_bool\":\"Invalid value.\",\"not_a_date\":\"Not a valid date.\",\"required\":\"May not be empty.\",\"unknown_choice\":\"Unknown choice.\",\"choose_one\":\"Choose at least one.\",\"below_model_floor\":\"Lower than this model reaches stably.\",\"not_an_entity\":\"This kind of entity does not fit here.\",\"entity_missing\":\"Entity not found.\",\"unknown_key\":\"Unknown setting.\",\"p1_missing\":\"Choose a grid meter.\",\"p1_pair_incomplete\":\"Choose both the import and the export sensor.\",\"p1_pair_same\":\"Import and export must be two different sensors.\",\"excluded_needs_counter\":\"The climate entity only works together with the air conditioner's energy counter. Choose the counter or clear the climate entity.\",\"failed\":\"Saving failed. Please try again.\",\"range\":\"Choose a value from {min} to {max}{unit}.\",\"entity_domain\":\"This field expects a {domain} entity\",\"wrong_country\":\"This supplier is not in the chosen country.\",\"wrong_region\":\"This grid area is not in the chosen region.\",\"supplier_all_in\":\"This is your supplier's all-in price. ZEPHYR needs the bare market price (Nord Pool, ENTSO-E or EnergyZero) and calculates your supplier's price itself. Choose a market source, and your supplier under Tariffs.\",\"supplier_no_price\":\"This supplier's integration has no sensor with the electricity price of now (in €/kWh). Choose a market source (Nord Pool, ENTSO-E or EnergyZero) and your supplier under Tariffs.\",\"nordpool_not_loaded\":\"HA's own Nord Pool is not loaded, so this sensor gives no prices. Most often the Nord Pool integration from HACS (same name) replaces it. Choose that HACS sensor, set up without VAT and surcharge, or remove the HACS version, restart HA and add Nord Pool again.\"},\"vac_active\":\"On vacation\",\"vac_home\":\"At home\",\"vac_off\":\"The planner uses the normal use.\",\"vac_until\":\"Until {until}. Until then the planner uses the use while away and charges in time for the return.\",\"vac_open\":\"Without an end date; switch it off when you are back.\",\"vac_auto\":\"On by itself since {since}: nobody has been home for 24 hours (option below). Goes off as soon as someone comes home.\",\"vac_until_label\":\"Back on\",\"vac_start\":\"Start vacation\",\"vac_stop\":\"End vacation\",\"vac_help\":\"During a vacation the planner uses the standby use and learns it apart; the normal use profile stays clean. An end date is optional.\",\"house_note\":\"When you usually run your appliances. One tap under Prices and plan lets ZEPHYR pick the cheapest start within this window. Changing the window reloads ZEPHYR briefly.\",\"house_floor_scheme\":\"only with the house picture; kept\",\"house_floor\":\"Floor\",\"save\":\"Save\",\"discard\":\"Cancel\",\"floors\":{\"attic\":\"Attic\",\"first\":\"First floor\",\"ground\":\"Ground floor\",\"shed\":\"Shed\",\"outside\":\"Outside\",\"basement\":\"Basement\"},\"appl_learned\":\"learned from {n} runs\",\"appl_default\":\"standard profile\",\"appl_airco\":\"not from the battery (Large consumers)\",\"appl_from\":\"Not before\",\"appl_until\":\"Done by\",\"appl_parts\":\"Parts of the day\",\"parts\":{\"morning\":\"Morning\",\"afternoon\":\"Afternoon\",\"evening\":\"Evening\",\"night\":\"Night\"},\"part_hours\":{\"morning\":\"6–12 h\",\"afternoon\":\"12–18 h\",\"evening\":\"18–24 h\",\"night\":\"0–6 h\"},\"appl_shown\":\"Show on Power\",\"appl_after\":\"Always after the washing\",\"appl_after_help\":\"plan the dryer along (once, after the last wash) when you plan the washing\",\"sections\":{\"meter\":\"Meter\",\"prices\":\"Prices\",\"solar\":\"Solar\",\"counters\":\"Counters\",\"plan\":\"Plan\",\"curtail\":\"Curtail\",\"solar_charge\":\"Charging from solar\"},\"group_sub\":{\"battery\":\"sets, min, max, calibration\",\"tariffs\":\"supplier, margins, fixed costs\",\"corrections\":\"heat pump, air conditioner, charge point, Quooker\",\"vacation\":\"nobody home\",\"house\":\"appliances, floor\",\"testing\":\"live after restart\",\"about\":\"version, support\",\"general\":\"language, notifications, house\",\"consumers\":\"appliances, air conditioning, charger, water heater\",\"experimental\":\"not finished yet\"},\"sets_one\":\"Set\",\"sets_many\":\"Sets\",\"sets_sub\":\"name and phase\",\"sets_unknown\":\"Phase unknown for {sets}: ZEPHYR then assumes the worst case.\",\"phase_box\":\"Power per phase\",\"phase_box_sub\":\"optional · for the diagnostics and recognising each set's phase\",\"phase_import\":\"Import\",\"phase_export\":\"Export\",\"phase_power\":\"Power\",\"table_from\":\"from the table\",\"table_own\":\"own amount\",\"table_source\":\"source: {source}\",\"table_checked\":\"checked {date}\",\"table_published\":\"published {value} incl. VAT\",\"table_value\":\"table: {value}\",\"table_unpublished\":\"Not published by {supplier}\",\"table_missing_export\":\"Fill in your sell fee (contract confirmation or annual statement). Until then ZEPHYR values export at the bare market price.\",\"table_missing_certificates\":\"Fill in the green power and CHP contribution. {supplier} lists it on the tariff card, usually around 1.5 c€/kWh. Until you do, your import price is a bit low.\",\"table_missing_fee\":\"{supplier} publishes no fixed fee in the table: the fixed costs per month only hold data management. Fill in Fixed per month.\",\"target_box\":\"Grid target\",\"target_box_sub\":\"What the battery aims for. + = import, − = export.\",\"target_dir\":{\"import\":\"{w} W import\",\"export\":\"{w} W export\",\"zero\":\"0 W\"},\"target_crossed\":\"The charge target is above the deliver target. That works, but the battery may switch between charging and delivering more often.\",\"target_more\":{\"t1\":\"Default: delivering +5 W, charging −30 W. That gives the least import and export.\",\"t2\":\"Some meters misbehave when they often switch between import and export. Then pick a positive number for both (e.g. +25 W). The meter stays on the import side. That costs some extra import: at +25 W about 0.025 kWh per hour the battery delivers or charges.\",\"t3\":\"Charge target above 0: the battery then charges that many watts from the grid.\",\"t4\":\"Switching per season can be done with an HA automation on the entities Grid target while delivering and Grid target while charging.\",\"t5\":\"With a negative feed-in price ZEPHYR never exports, not even when the deliver target is negative.\"},\"target_slow\":\"Your meter reports every {s} s (DSMR 4 or older): some of those meters handle switching between import and export badly.\",\"target_fast\":\"Your meter is fast enough; you can set this back to the default.\",\"section_sub\":{\"solar_charge\":\"ZEPHYR only charges from solar once the surplus has been large enough for a while, and only stops once you have been importing for a while. So the battery switches on and off less often: that spares the relay, and a small surplus earns little anyway.\"},\"solar_below_min\":\"Below the minimum power ({w} W) the battery still starts only at the minimum.\",\"auto\":\"automatic\",\"auto_sets\":\"Automatic: {w} ({build}, as the sets report).\",\"auto_set\":\"Automatic: {w}, as the set reports.\",\"auto_own\":\"Own maximum; automatic would be {w}.\",\"auto_above\":\"Higher than the sets allow; ZEPHYR uses {w}.\",\"auto_fuse_1\":\"Automatic: {a} A, the usual fuse with 1 phase.\",\"auto_fuse_3\":\"Automatic: {a} A per phase, the usual fuse with 3 phases.\",\"grid_import_tip\":\"Recommended with a charge point or heat pump.\",\"fixed_note\":\"Fixed or variable contract: fill in the amounts per kWh from your tariff sheet, incl. VAT. Energy tax and VAT come from the tariff table; the market price does not count.\",\"appl_base_load\":\"This appliance is always on; it is already part of the base use.\",\"switched_own\":\"Switched to own tariffs: the amounts of {supplier} are filled in, with your change. Adjust what you like; Cancel undoes it.\",\"supplier_note_kept\":\"With a supplier the amounts from the tariff table apply ({source}). Fill in an amount yourself and you switch to own tariffs; your own amounts are kept there.\",\"p1_on_change\":\"Your grid meter only reports when the value changes. ZEPHYR works around it, but a sensor that reports every telegram is better. With the DSMR integration these are often the power sensors for import and export (Power consumption and Power production).\",\"auto_group_fuse\":\"Automatic: {a} A (more than one set).\",\"src_loading\":\"Looking for price sources…\",\"src_recommended\":\"Recommended\",\"src_quarter\":\"per quarter\",\"src_hour\":\"per hour\",\"src_other\":\"Other sensor…\",\"src_hour_tip\":\"Set the integration to quarter-hour prices if it can.\",\"src_not_bare\":\"The chosen price sensor is not bare ({label}): ZEPHYR adds markup, tax and VAT itself.\",\"src_use\":\"Use {name}\",\"src\":{\"bare\":\"bare price\",\"vat\":\"with VAT\",\"markup\":\"with markup or tax\",\"cents\":\"in cents\",\"different\":\"differs from EnergyZero\",\"unknown\":\"cannot be checked yet\",\"not_supported_yet\":\"not supported yet\",\"supplier_all_in\":\"supplier price, all-in\",\"supplier_no_price\":\"supplier without a price sensor\",\"currency\":\"not in euro\",\"converts_vat\":\"ZEPHYR takes the VAT off\",\"converts_cents\":\"ZEPHYR turns cents into euros\",\"nordpool_not_loaded\":\"HA's Nord Pool not loaded\"},\"src_change\":\"Choose another source ({n} found)\",\"grid_area_region_first\":\"Choose the region first.\",\"grid_area_pick\":\"Choose your grid area\",\"supplier_search\":\"Search or choose a supplier\",\"supplier_popular\":\"Well known\",\"supplier_all\":\"All suppliers (A–Z) · {n}\",\"supplier_none\":\"No supplier found.\",\"contract_kind\":{\"dynamic\":\"dynamic\",\"fixed\":\"fixed\",\"variable\":\"variable\"},\"capacity_tariff\":\"Capacity tariff: € {eur} per kW per year, at least {min} kW.\",\"capacity_tariff_excl\":\"Capacity tariff: € {eur} per kW per year excl. VAT, at least {min} kW.\",\"supplier_unsupported\":\"ZEPHYR does not compute a fixed or variable contract in Belgium yet. Choose a dynamic supplier or Own tariffs.\",\"supplier_values_missing\":\"The tariff table has no amounts for this supplier yet. For now choose Own tariffs.\",\"grid_area_needed\":\"Choose your grid area: without it ZEPHYR computes no Belgian prices.\",\"own_value\":\"Own value\",\"back_table\":\"back to the table ({value})\",\"back_auto\":\"back to automatic ({value})\",\"back_default\":\"back to the standard ({value})\",\"preferred_none\":\"None (by state of charge)\",\"preferred_overruled\":\"On: this takes precedence over the preferred set.\",\"src_replaced\":\"Your price source was your supplier's all-in price ({from}). That counts taxes twice and has no prices ahead; ZEPHYR now uses {to}.\",\"src_replaced_none\":\"Your supplier's all-in price ({from}) is no source, and ZEPHYR found no market price. Choose Nord Pool, ENTSO-e or EnergyZero; until then ZEPHYR makes no plan.\",\"src_choose_other\":\"Choose another source\",\"src_bare_how\":\"How to make a bare sensor\",\"src_bare_steps\":\"Nord Pool (Marketplace): add the integration once more, or open its options, and set VAT to 0 and additional costs to {{ 0.0 }}. ENTSO-e: VAT 0 and no price template. Then choose that new sensor here.\",\"src_or_all_in\":\"Or switch on This source is all-in already below: ZEPHYR then works the price back and counts nothing twice.\",\"solar_where\":\"Where are these panels?\",\"solar_where_roof\":\"Roof\",\"solar_where_shed\":\"Shed\",\"inverters\":{\"title\":\"Solar panels and inverters\",\"how\":\"At a negative export price, or below the threshold below, the largest inverter with a limit regulates finely. If that is not enough and inverters may switch off, the others go off, smallest first. Once the price is above the threshold again, ZEPHYR puts everything back.\",\"count_set\":\"{n} set\",\"count_sets\":\"{n} sets\",\"count_one\":\"1 inverter\",\"count\":\"{n} inverters\",\"set\":\"Zendure set\",\"set_panels\":\"{set} (own panels)\",\"set_hint\":\"ZEPHYR handles this itself through the set: the panels charge the battery and feed the house, nothing goes to the grid. Nothing to set.\",\"roles\":{\"regulator\":\"regulates finely\",\"unit\":\"goes off when needed\",\"export_limit\":\"blocks export\",\"set\":\"does not export\"},\"name\":\"Name\",\"name_n\":\"Inverter {n}\",\"kind\":\"Kind\",\"kinds\":{\"limit\":\"Limit (%)\",\"switch\":\"On/off\",\"export_limit\":\"Export limiter\"},\"entity\":\"Entity\",\"kind_hint\":{\"limit\":\"Number entity in %, e.g. Active power limit of SolarEdge.\",\"switch\":\"Switch: on = produces, off = curtailed.\",\"export_limit\":\"Switch: on = no export. A switch set up earlier is here.\"},\"rated\":\"Rated power\",\"rated_optional\":\"optional\",\"add\":\"Add inverter\",\"errors\":{\"required\":\"Required.\",\"not_number\":\"Choose a number entity (number.…).\",\"not_switch\":\"Choose a switch (switch.…).\",\"not_found\":\"This entity does not exist in HA.\",\"bad_number\":\"Enter a power in W.\",\"bad_min\":\"Enter 0 to 2,000 W.\"},\"switch\":\"On/off switch (optional)\",\"switch_hint\":\"Does your inverter still deliver power at 0 %? Then also choose its switch. ZEPHYR limits first, and only switches it off when there is still a surplus below the threshold.\",\"min\":\"Power at 0 %\",\"min_hint\":\"What the inverter still delivers at 0 %, for example 190 W. ZEPHYR only switches it on again when your house takes more than this from the grid, so it does not keep switching on and off.\",\"pending\":\"Inverters changed, not saved yet\"},\"appl_name\":\"Name\",\"appl_name_hint\":\"No name of its own yet ({id}). Change it and save.\",\"appl_name_empty\":\"Give it a name.\",\"appl_name_long\":\"At most 40 characters.\",\"appl_name_taken\":\"This name is already in use.\",\"appl_which\":\"Appliances are programmes ZEPHYR plans at the cheapest moment: dishwasher, washing machine, dryer. Something forecast on its own or not fed by the battery (air conditioner, heat pump, charger, Quooker) belongs under Large consumers. Put a plug under one of the two.\",\"appl_add\":\"Add appliance\",\"appl_remove\":\"Remove\",\"appl_remove_ask\":\"Remove? The learned programmes are lost.\",\"fc_hours\":\"looks {h} hours ahead\",\"fc_error\":\"fetching failed\",\"fc_not_installed\":\"not installed (Marketplace)\",\"fc_best\":\"best\",\"fc_error_mean\":\"mean error € {e}\",\"fc_off\":\"Off\",\"fc_epex_note\":\"Free public forecast, no guarantee. ZEPHYR asks it every 6 hours when Measure EpexPredictor is on or when you choose it.\",\"fc_none_found\":\"Install ha-jeroen-nl (with your own API key) or DynTarNL from the Marketplace.\",\"fc_current_unusable\":\"Set now: {entity} (not usable: no forecast). Choose a source below.\",\"fc_pending\":\"being fetched…\",\"fc_epex_off\":\"not asked (turn on Measure EpexPredictor or choose it)\",\"fc_no_forecast\":\"no forecast, known prices only\",\"about\":{\"changelog\":\"What's new\",\"issue\":\"Report a problem\",\"support\":\"Support ZEPHYR\",\"support_text\":\"ZEPHYR is free and open source, and built in spare time. If it is useful to you, you can support its development with a small donation. It is optional: ZEPHYR stays free.\",\"donate\":\"Donate on Ko-fi\",\"scan\":\"Or scan with your phone\"},\"breaker_also\":\"Also on this breaker:\",\"breaker_needs_fuse\":\"Fill in the sets' group fuse, otherwise this does nothing.\",\"table_missing_import\":\"{supplier} does not publish the markup on purchase (only in the app or on the invoice). Fill it in here, excluding VAT. Until then ZEPHYR counts no markup: your purchase price is about 1–3 ct too low.\",\"table_missing_other\":\"Not published by {supplier}; fill in the amount.\",\"supplier_note_missing\":\"{supplier} does not publish everything: fill in the fields with a warning yourself. For those you stay on {supplier}.\",\"table_missing_import_top\":\"The markup on purchase is missing: {supplier} does not publish it. Fill it in at Purchase markup; until then your purchase prices are about 1–3 ct too low.\",\"bonus_no_export\":\"ZEPHYR does not export from the battery to the grid inside the window ({window} this month), so your solar bonus stays safe. Supplying your own house goes on as usual.\",\"house_temp_own_line\":\"Your heat pump already has its own line; it does not count twice here.\",\"house_temp_own_line_other\":\"A consumer with On outdoor temperature already has its own line; it does not count twice here.\",\"bonus_use\":\"Solar bonus {period}: {used} of {cap}.\",\"bonus_full\":\"Solar bonus {period}: the cap of {cap} is reached; ZEPHYR calculates without the bonus.\",\"bonus_calendar_year\":\"this calendar year\",\"bonus_contract_year\":\"this contract year\",\"bonus_household\":\"{supplier} gives no solar bonus to households with a home battery. ZEPHYR therefore calculates without the bonus.\",\"solar_from_sets\":\"The solar of the sets counts now. If you also have an inverter with panels, choose its counter here; the sets' solar still counts too.\",\"min_below_floor\":\"Lower than the set can do; ZEPHYR uses {w}.\",\"tariff_option_source\":\"Source\",\"tariff_option_checked\":\"checked {date}\",\"tariff_option_failed\":\"Saving failed; try again.\",\"experimental\":{\"intro\":\"Functions to try before they are finished. They can change or disappear again.\",\"hide\":\"Hide Experimental\",\"none\":\"There is nothing to try right now.\"},\"theme\":{\"label\":\"Theme\",\"help\":\"Automatic follows Home Assistant. Light or Dark applies to this browser only.\",\"auto\":\"Automatic\",\"light\":\"Light\",\"dark\":\"Dark\"},\"src_why_grey\":\"Cannot be chosen ({label}): ZEPHYR wants the bare market price and adds markup, tax and VAT itself.\",\"src_none_bare\":\"No bare price source found. The Nord Pool integration that comes with Home Assistant always gives the bare price: Settings → Devices & services → Add integration → Nord Pool.\",\"plan72\":{\"label\":\"72 hours in Prices and plan\",\"help\":\"A 72 hours button with today, tomorrow and the day after. The day after is a forecast (striped). Applies to this browser and at once, without saving.\"},\"sf_prev_title\":\"What the correction changes\",\"sf_prev_learning\":\"ZEPHYR is still learning; after a night this shows what the correction would change.\",\"sf_prev_today\":\"Today: forecast → corrected\",\"sf_prev_error\":\"Mean error per day, last {n} days\",\"sf_prev_on\":\"On: the planner uses the corrected figure.\",\"sf_prev_off\":\"Off: the planner uses the forecast itself; this is for comparison.\",\"sf_prev_more\":\"Per day in Diagnostics\",\"be\":{\"contract\":\"Own contract (Belgium)\",\"contract_sub\":\"All amounts excl. VAT, as on your tariff sheet (a price with 6 % VAT divided by 1.06). Empty: the value from the tariff table.\",\"energy_price\":{\"label\":\"Energy price per kWh\",\"help\":\"Your fixed price per kWh, excl. VAT, as on your tariff sheet.\",\"more\":\"With a fixed price for use ZEPHYR uses no Belpex for use. Fill in your energy price per kWh here, excl. VAT (a price with 6 % VAT divided by 1.06). Grid costs, levies and the capacity tariff come from the tariff table of your grid area.\"},\"injection_margin\":{\"label\":\"Injection margin\",\"help\":\"Added to Belpex (a deduction is negative), excl. VAT. Empty: the table.\",\"more\":\"Your injection price is factor × Belpex + this margin. If your supplier keeps a fee, enter it negative, e.g. −0.012. With a fixed injection price, set the injection factor to 0 and fill in the price here. Empty: the table's value.\"},\"factor_export_fixed_help\":\"The factor on Belpex in your injection formula, for example 0.95. Empty: 1.0.\"},\"raise_own_one\":\"{set} has its own charge limit of {w}, for example from HEMS or another controller.\",\"raise_own_many\":\"One or more sets have their own lower charge limit, for example from HEMS or another controller.\",\"vac_cal_next\":\"Next vacation in the calendar\",\"vac_cal_now\":\"Vacation in the calendar, now\",\"vac_cal_until\":\"until {until}\",\"vac_cal_more\":\"+ {n} later\",\"vac_cal_none\":\"No vacation in the calendar in the next 30 days.\",\"sell_view\":{\"label\":\"Export price in the price chart\",\"help\":\"As the faint lower part of each bar (the full-colour part above is the gap to the import price), as a line, or not. Applies to this browser; the prices card has its own option.\"},\"cents_unit\":\"ct per kWh\",\"curtail_now\":{\"curtailed\":\"Now: {price} → curtailed\",\"below\":\"Now: {price} → below the threshold; the battery charges first, the rest is curtailed\",\"above\":\"Now: {price} → not curtailed\",\"no_inverter\":\"Without an inverter in the list the threshold only applies to the sets' own panels: they do not export then.\"}}"),
	airco: {
		blocked: "{name} {kw} · not from the battery",
		kept_off: "({kw} kept off the battery now)",
		allowed: "Air conditioner {mode} · may use the battery",
		estimate: "estimate",
		estimate_more: "Estimated from the air conditioner's energy counter (steps of {kwh} kWh). Between two steps the estimate drops by itself; ZEPHYR sees a stop at once from the climate entity.",
		blocked_many: "{who} {kw} · not from the battery",
		blocked_many_unknown: "{who} · not from the battery",
		blocked_on: "{name} on · not from the battery",
		on_pending: "on · estimate follows",
		on: "on",
		pending: "estimate follows",
		pending_more: "The power follows at the first step of the energy counter (usually within 15 minutes after a restart)."
	},
	control: {
		mode: "Mode",
		live_title: "Turn on live control",
		live_text: "ZEPHYR will really control the battery. You can always turn it off with the same button.",
		live_blocked: "Live control is not possible now:",
		live_start: "Control live",
		cancel: "Cancel",
		failed: "Did not work: {error}",
		close: "Close",
		blocker: {
			no_p1: "No grid meter chosen.",
			p1_silent: "The grid meter is not reporting.",
			no_sets: "No sets.",
			offline: "{set} is offline.",
			serial: "{set} reports a different serial number.",
			fault: "{set} reports an error.",
			test: "A write test is running.",
			foreign: "{set} is still controlled by another system. Switch that off first; live is possible 5 minutes after it stopped.",
			elsewhere: "{set} is also in {integration}. Remove the set there or disable that integration; then live is possible. For the Zendure integration (zendure_ha) this is enough too: set its Operation to Off, then it only reads."
		},
		shadow_title: "Go to shadow?",
		shadow_text: "ZEPHYR stops controlling; the sets keep their last setting. ZEPHYR keeps measuring and planning.",
		shadow_start: "Go to shadow"
	},
	diag: /* @__PURE__ */ JSON.parse("{\"title\":\"Diagnostics\",\"intro\":\"For an issue on GitHub or help on the forum: download the diagnostics. Serial numbers and IP addresses are left out; your entity names are included.\",\"download\":\"Download diagnostics\",\"export\":\"Download cost log\",\"busy\":\"Working…\",\"exported\":\"{path} downloaded ({rows} quarters).\",\"failed\":\"Did not work: {error}\",\"counters\":\"Writes, last 24 hours\",\"set\":\"Set\",\"ram\":\"Power\",\"flash\":\"Flash\",\"relay\":\"Relay (sent)\",\"failed_col\":\"Failed\",\"counters_note\":\"Power commands go to working memory; standby and charge limits to flash (as few as possible). Relay counts the switches between delivering, charging and off.\",\"last_error\":\"Last error: {error}\",\"no_sets\":\"No sets.\",\"events\":\"Events\",\"refresh\":\"Refresh\",\"no_events\":\"No events since the last start.\",\"kind\":{\"control\":\"Control\",\"mode\":\"Mode\",\"live\":\"Live\",\"airco\":\"Off the battery\",\"write\":\"Flash\",\"warning\":\"Warning\"},\"event\":{\"reason_code\":\"Reason: {code}\",\"mode\":\"Mode: {mode}\",\"live\":\"Live control on\",\"shadow\":\"Live control off (shadow mode)\",\"test\":\"Write test {power} W\",\"test_end\":\"Write test finished\",\"second_controller\":\"Something else controls the set too (second controller)\",\"smartmode_reverted\":\"{set}: fell back to its own control {count}× in an hour\",\"excluded_on\":\"{name} outside the battery: {kw}\",\"excluded_off\":\"{name} no longer outside the battery\",\"flash\":\"{set}: {cause} written to flash\",\"max_limit\":\"{set}: {parts} W (not by ZEPHYR)\",\"max_limit_blocked\":\"{set}: {parts} W (blocked, not by ZEPHYR)\",\"max_charge\":\"max charge {from} → {to}\",\"max_deliver\":\"deliver {from} → {to}\",\"packs\":\"{set}: {from} → {to} packs, {kwh_from} → {kwh_to} kWh\",\"excluded_many\":\"{n} consumers\",\"set_meter_mismatch\":\"{set}: meter and set differ for 10 minutes ({w}, {pct} %)\",\"charge_max\":\"{set}: charge limit {from} → {to} W on your request\",\"charge_max_not\":\"{set}: charge limit {to} W not written: {why}\",\"max_limit_own\":\"{set}: charge limit {w} W (by you via ZEPHYR)\"},\"cause\":{\"standby\":\"standby\",\"soc_limits\":\"charge limits\",\"test\":\"write test\",\"grid_reverse\":\"export block\"},\"counters_shadow\":\"Commands, last 24 hours (shadow)\",\"shadow_counts\":\"Shadow mode: counted what ZEPHYR would send. Nothing was written to the set; Failed only counts real writes.\",\"profile\":\"Use profile\",\"workday\":\"Workday\",\"weekend\":\"Weekend\",\"profile_source\":\"Learned use per hour that the planner works with. Source: {source}.\",\"profile_total\":\"House per day: {kwh} kWh\",\"profile_airco\":\"{what} {kwh} kWh (not from the battery)\",\"profile_house\":\"House (without {what})\",\"profile_airco_legend\":\"{What}\",\"profile_learned\":\"not learned yet ({n} of 24 are): the planner uses the mean there, {mean} kWh per hour\",\"profile_hour\":\"{hour}:00 · house {house} kWh · {what} {airco} kWh · measured {n}×\",\"profile_empty_workday\":\"No workdays learned yet. Until then the planner uses the mean for every hour ({mean} kWh).\",\"profile_empty_weekend\":\"No weekend days learned yet. Until then the planner uses the mean for every hour on Saturday and Sunday ({mean} kWh).\",\"check_title\":\"Plan against reality\",\"check_intro\":\"What the plan of the evening before expected, next to what happened. Last {n} whole days; only quarters that had a plan.\",\"check_none\":\"No whole day with a plan from the day before yet. This fills from tomorrow.\",\"check_expected\":\"Expected\",\"check_actual\":\"Measured\",\"check_diff\":\"Difference\",\"check_daily\":\"Mean miss per day\",\"check_per_day\":\"Per day: {metric}\",\"check_partial\":\"{n} of {of} quarters with a plan\",\"m_load\":\"House use\",\"m_solar\":\"Solar\",\"m_import\":\"Import\",\"m_export\":\"Export\",\"m_cost\":\"Cost\",\"energy_title\":\"Energy counters\",\"energy_sub\":\"ZEPHYR's own counters per set (kWh since the start), with what was filled in after a gap\",\"energy_charged\":\"Charged\",\"energy_discharged\":\"Delivered\",\"energy_solar\":\"Solar\",\"energy_estimated\":\"Estimated\",\"energy_failed\":\"Failed reads\",\"energy_total\":\"Total\",\"energy_open\":\"Set unreachable since {since}: filled in once it is back.\",\"energy_open_restart\":\"Restart since {since}: filled in at the first report.\",\"energy_gaps\":\"Latest gaps\",\"energy_no_gaps\":\"No gaps: the counters ran without a break.\",\"energy_m_none\":\"nothing to fill in\",\"energy_m_interpolate\":\"interpolated\",\"energy_m_soc\":\"from the state of charge\",\"energy_restart\":\"restart\",\"energy_nothing\":\"0 kWh\",\"energy_note\":\"Estimated = filled in after a gap (interpolated for short gaps, else from the change in state of charge). Failed reads count since ZEPHYR started.\",\"peaks_title\":\"Short peaks\",\"peaks_line\":\"Short peaks from the grid: today {today} ({n}×), on average {mean} per day\",\"peaks_info\":\"ZEPHYR does not follow sudden rises of more than 800 W (like a boiling-water tap) for the first 10 s. That saves writes and back-and-forth; this energy comes from the grid.\",\"peaks_bars\":\"Short peaks per day, last 14 days\",\"peaks_note\":\"After a restart of HA this series starts again.\",\"appl_title\":\"Appliance profiles\",\"appl_empty\":\"No appliances yet. Add them in Devices & services → ZEPHYR → Add appliance.\",\"appl_learned\":\"learned from {n} runs\",\"appl_default\":\"standard profile\",\"appl_per_run\":\"{kwh} and {time} per run\",\"appl_plug\":\"with plug\",\"appl_noplug\":\"without plug\",\"appl_running\":\"Running now\",\"appl_chart\":\"Power per minute of a run, up to {max} W\",\"appl_max\":\"max {w} W\",\"kind_washer\":\"washing machine\",\"kind_dryer\":\"dryer\",\"kind_dishwasher\":\"dishwasher\",\"kind_other\":\"other\",\"sec_planner\":\"Planner\",\"sec_measure\":\"Measurement and set\",\"sec_log\":\"Log\",\"energy_gaps_all\":\"Show all {n} gaps\",\"energy_gaps_less\":\"Show fewer\",\"relay_days\":\"Switches per day · {set}\",\"day\":\"Day\",\"relay_total\":\"Total (set)\",\"relay_total_tip\":\"what the set itself reported (acStatus, else packState)\",\"cause_start\":\"Start\",\"cause_stop\":\"Stop\",\"cause_direction\":\"Direction\",\"cause_standby\":\"Standby\",\"cause_set\":\"Set itself\",\"cause_start_tip\":\"idle → charging or delivering\",\"cause_stop_tip\":\"to 0 W\",\"cause_direction_tip\":\"charging ↔ delivering\",\"cause_standby_tip\":\"to standby\",\"cause_set_tip\":\"what the set did itself, e.g. full\",\"relay_mismatch\":\"On this day the set's relay switched {n} times or more, far more than ZEPHYR asked. That wears the relay.\",\"appl_base_load\":\"This appliance is always on; it is already part of the base use.\",\"run_start\":\"Start\",\"run_minutes\":\"Duration\",\"run_peak\":\"Peak\",\"run_counts\":\"Counts\",\"run_counted\":\"counts\",\"run_not_counted\":\"does not count\",\"run_reason_too_small\":\"too little energy for a run of this kind of appliance\",\"run_reason_no_heating\":\"no heating element seen (≥ 1,000 W)\",\"run_reason_other\":\"not a run of this kind of appliance\",\"runs_all\":\"all {n} runs\",\"runs_less\":\"fewer runs\",\"appl_base_w\":\"Base of the plug: {w}\",\"appl_kind_more\":\"More about what counts as a run\",\"appl_kind_tip\":\"Dishwasher, washing machine and condenser dryer: a run only counts with a heating element and enough energy. A heat-pump dryer needs no element.\",\"run_merged\":\"{n} merged\",\"exec_all\":\"Show all {n} days\",\"exec_title\":\"Execution per day\",\"exec_quarters\":\"{n} quarters\",\"exec_missed\":\"{n} not carried out\",\"exec_min\":\"{n} min\",\"exec_twin\":\"against the shadow\",\"exec_twin_tip\":\"Compared with what ZEPHYR would have done (shadow).\",\"exec_why\":{\"full\":\"full\",\"empty\":\"empty\",\"idle_small\":\"small demand\",\"switching\":\"switching\",\"standby_mode\":\"standby\",\"no_set\":\"no set\",\"blocked\":\"blocked\",\"temperature\":\"temperature\",\"calibrating\":\"calibration\",\"p1_lost\":\"no grid meter\",\"p1_stale\":\"grid meter not fresh\",\"p1_missing\":\"no grid meter\",\"p1_too_slow\":\"grid meter too slow\",\"p1_probe\":\"grid meter test\",\"p1_hold_fixed\":\"grid meter silent: held\",\"plan_charge_wait\":\"waiting\",\"delivering\":\"delivering\",\"charging_solar\":\"solar charging\",\"charging_solar_skipped\":\"too little solar\",\"not_expensive\":\"price not high\",\"no_prices\":\"no prices\",\"recharge_min\":\"recharging\",\"fast_charge\":\"fast charging\",\"fast_discharge\":\"fast discharging\",\"plan_hold\":\"holding\",\"plan_charge\":\"charging\",\"plan_export\":\"exporting\",\"pulsing_load\":\"pulsing load\",\"keep_awake\":\"staying awake\",\"peak_shaving\":\"quarter peak\",\"peak_exceeded\":\"peak exceeded\",\"plan_hold_export\":\"holding\",\"plan_export_solar\":\"own solar to the grid\",\"plan_buffer_hold\":\"keeping the buffer\",\"reserve_charge\":\"reserve\",\"peak_reserve_hold\":\"reserve for peaks\",\"plan_buffer_peak_hold\":\"buffer and reserve for peaks\",\"bonus_no_export\":\"solar bonus: house only\",\"passing_offgrid\":\"passing to the off-grid socket\",\"passing_solar\":\"solar straight to the house\",\"empty_solar\":\"battery empty: only the solar to the house\"},\"exec_changed\":\"Plan adjusted: {n} quarters different from the day plan\",\"changed_by\":\"by {why}\",\"changed_why\":{\"settings\":\"setting\",\"prices\":\"new prices\",\"forecast\":\"solar forecast\",\"start\":\"restart\",\"replan\":\"recalculation\"},\"cons_title\":\"Large consumers: expected and measured\",\"cons_intro\":\"Consumers on the outdoor temperature: what ZEPHYR expected for the day against what the counters measured.\",\"cons_days\":\"{n} days\",\"cons_per_day\":\"Per day\",\"cons_row\":\"expected {exp}, measured {act}\",\"cons_dd\":\"{n} degree days\",\"power_switches\":\"Switches\",\"power_switches_tip\":\"how often the set started charging or delivering (on power)\",\"power_switches_day_tip\":\"started charging: {charge} · started delivering: {deliver} · asked by ZEPHYR: {own}\",\"status_switches\":\"Status changes (set)\",\"status_switches_tip\":\"what the set reported itself (acStatus, else packState)\",\"full_idle\":\"of which full at rest\",\"full_idle_tip\":\"status changes the set made itself with a full battery at rest (0 W, limits 0)\",\"read_only_elsewhere\":\"Also in Zendure-HA (read only): {sets}. Do not change settings of the set there. When Operation is no longer Off, ZEPHYR goes back to shadow.\",\"ht_title\":\"House on outdoor temperature\",\"ht_sub\":\"House use per day (without the consumers counted apart) against the degree days below {c} °C.\",\"ht_sub_cool\":\"House use per day (without the consumers counted apart) against the cooling degree days above {c} °C.\",\"ht_active\":\"About {a} kWh extra per degree day.\",\"ht_more_tomorrow\":\"Tomorrow +{kwh} kWh expected (colder than these weeks).\",\"ht_less_tomorrow\":\"Tomorrow −{kwh} kWh expected (milder than these weeks).\",\"ht_more_today\":\"Today +{kwh} kWh expected (colder than these weeks).\",\"ht_less_today\":\"Today −{kwh} kWh expected (milder than these weeks).\",\"ht_days\":\"{n} of {of} days so far; then the plan uses it.\",\"ht_spread\":\"Not enough difference in temperature seen yet.\",\"ht_no_slope\":\"No clear link with the outdoor temperature; the plan does not use it.\",\"ht_x\":\"degree days\",\"ht_x_cool\":\"cooling degree days\",\"ht_point\":\"{date}: {x} degree days, {kwh} kWh\",\"ht_removed\":\"left out\",\"ht_n\":\"{n} days\",\"sf_title\":\"Solar forecast\",\"sf_on_pill\":\"correction on\",\"sf_off_pill\":\"correction off\",\"sf_learning\":\"ZEPHYR is still learning. After a night this shows how well the forecast fits.\",\"sf_err_raw\":\"Mean error per day, forecast\",\"sf_err_corr\":\"With ZEPHYR's correction\",\"sf_bias_high\":\"on average {kwh} too high\",\"sf_bias_low\":\"on average {kwh} too low\",\"sf_days\":\"Over {n} days. The correction for each day is computed without that day.\",\"sf_chart\":\"Solar forecast and real yield per day\",\"sf_actual\":\"real yield\",\"sf_forecast\":\"forecast\",\"sf_corrected\":\"corrected\",\"sf_band\":\"10–90 %\",\"sf_on\":\"The correction is on: the planner uses the corrected forecast.\",\"sf_off\":\"The correction is off: it is shown here for comparison only.\",\"sf_setting\":\"To the setting\",\"sf_learned\":\"What ZEPHYR learned\",\"sf_per_month\":\"Per month\",\"sf_per_hour\":\"Per hour\",\"sf_n_days\":\"{n} days\",\"sf_shade\":\"shade?\",\"sf_ceiling\":\"{n} hours have a ceiling: the most the panels ever delivered in that hour.\",\"causes_title\":\"Why it differed from the plan\",\"causes_sum_more\":\"Over the last {n} days it cost {total} more than planned; {eur} of that came from {cause}.\",\"causes_sum_more_plain\":\"Over the last {n} days it cost {total} more than planned.\",\"causes_sum_less\":\"Over the last {n} days it cost {total} less than planned.\",\"causes_sum_regret\":\"With perfect knowledge beforehand it would have been {eur} cheaper ({n} days).\",\"causes_cheaper\":\"cheaper\",\"causes_dearer\":\"dearer\",\"causes_diff\":\"difference\",\"causes_regret\":\"could save\",\"cause_load\":\"use\",\"cause_solar\":\"sun\",\"cause_execution\":\"execution\",\"cause_plan_changed\":\"later plan\",\"cause_rest\":\"rest\",\"cause_load_lc\":\"the use\",\"cause_solar_lc\":\"the sun\",\"cause_execution_lc\":\"the execution\",\"cause_plan_changed_lc\":\"a later plan\",\"cause_rest_lc\":\"the rest\",\"causes_how\":\"How this is computed\",\"causes_how_text\":\"Per day ZEPHYR compares the plan of the day before with what happened. Use and sun: what it cost that they differed from the forecast. Execution: the controller did not do what the plan asked. Later plan: a newer plan chose differently. Rest: what remains (prices, rounding). Could save: the same day planned again at night with everything measured; the gap with the real cost. It is an estimate: nobody can plan with perfect knowledge.\",\"charge_max_why\":{\"shadow\":\"shadow mode\",\"not_supported\":\"set unreachable or maximum unknown\",\"too_high\":\"above what the model can handle\",\"flash_limit\":\"flash limit reached\",\"not_sent\":\"the set did not take the command\"}}"),
	savings: {
		title: "Savings from the battery",
		period: "Period",
		p_today: "Today",
		p_week: "This week",
		p_month: "This month",
		p_year: "This year",
		saved: "saved",
		lost: "lost",
		without: "Without battery",
		no_data: "No data for this period yet.",
		incomplete: "{n} of {total} quarters without data; the amounts are then too low.",
		solar_partial: "Solar over {n} of {total} quarters.",
		days_title: "Per day, last 30 days",
		days_total: "Together {amount} over {n} days.",
		unknown: "unknown",
		day_incomplete: "incomplete",
		leg_win: "Saved",
		leg_loss: "Lost",
		leg_part: "Day incomplete",
		split_title: "Where it comes from, {period}",
		solar_part: "Solar kept",
		solar_part_help: "Solar that went into the battery during the day and fed the house in the evening or night, instead of being exported at a lower price.",
		trade_part: "Price difference",
		trade_part_help: "Charging from the grid when power is cheap and delivering when it is expensive. After losses; can be negative when the difference was too small.",
		charged: "charged",
		delivered: "delivered",
		per_kwh: "saved per delivered kWh",
		notes_title: "What counts",
		note_compare: "Comparison: the same house and the same solar, once with and once without the battery, with your own tariffs per quarter.",
		note_fixed: "Fixed costs (standing charge, grid operator) are the same with and without the battery and do not count.",
		note_saldering: "Net metering runs until {date}; until then exporting is worth almost as much as importing, and keeping solar earns less.",
		note_since: "The cost log runs since {date}; nothing is known before that.",
		ps_today: "Today",
		ps_week: "Week",
		ps_month: "Month",
		ps_year: "Year",
		note_hourly: "Days before {date} were worked out afterwards from HA's hourly statistics, with the same method but per hour instead of per quarter: a little less precise.",
		day_hourly: "worked out per hour",
		leg_hourly: "Worked out per hour",
		optional: "optional",
		choose_entity: "Choose or type an entity",
		bf_title: "Work out earlier days",
		bf_intro: "The cost log measures since {date}. For the days before, ZEPHYR works out the savings from Home Assistant's hourly statistics: your grid meter's counters (from Settings), the battery's charge and discharge counters, solar and price.",
		bf_first: "From",
		bf_charge: "Battery charged (energy counter, kWh)",
		bf_discharge: "Battery delivered (energy counter, kWh)",
		bf_solar: "Solar (energy counter)",
		bf_price: "Price",
		bf_help: "Choose the set's counters from the period before ZEPHYR, for example those of the previous integration. Hours without a counter reading do not count; hours without a price get no amount. Working out again replaces the previous run.",
		bf_run: "Work out",
		bf_busy: "Working…",
		bf_clear: "Remove worked-out days ({n})",
		bf_done: "{n} days worked out ({first} – {last}). {skipped} hours without a counter reading, {unpriced} hours without a price.",
		bf_nothing: "No days to work out in this period.",
		bf_removed: "{n} worked-out days removed.",
		bf_err_no_counters: "First choose your grid meter's counters for import and export in Settings → Sources.",
		bf_err_no_battery_counters: "Choose the battery's charge and discharge counters.",
		bf_err_entity_missing: "Not found: {entities}.",
		bf_err_bad_date: "Invalid date.",
		bf_err_no_connection: "No connection with Home Assistant.",
		bf_price_ez: "EnergyZero (Dutch market price per hour, fetched)",
		bf_price_sensor: "A sensor with statistics in HA",
		bf_price_pick: "Price sensor",
		bf_ez_failed: "EnergyZero gave no prices for {n} day(s); try again later.",
		title_solar: "Savings from solar and battery",
		without_both: "Without solar and battery",
		sun_group: "Solar",
		sun_direct: "Solar used directly",
		sun_direct_help: "solar the house used straight away, instead of buying power.",
		sun_export: "Solar exported",
		sun_export_help: "Solar that went to the grid; until 2027 worth almost as much as import, plus a 10 % bonus by day.",
		sun_bonus: "Of which solar bonus {euro}.",
		sun_after_saldering: "From 1-1-2027 export only earns the market price + margin + bonus.",
		battery_group: "Battery",
		sun_total: "solar",
		self_consumption: "used yourself",
		note_solar: "Solar = what you would have paid more without solar panels: direct use at the buy price and export at the export price.",
		battery_only: "Battery only",
		day_split: "solar {sun}, battery {bat}",
		day_estimated: "partly estimated",
		leg_sun: "Solar",
		leg_estimated: "Partly estimated",
		bf_soc: "Battery state of charge (%)",
		bf_warn_pv: "Note: these counters belong to another Zendure integration and include the panels on the set; in summer that solar then counts as battery.",
		cost_today: "Cost today",
		cost_week: "Cost this week",
		cost_month: "Cost this month",
		cost_year: "Cost this year",
		p_yesterday: "Yesterday",
		ps_yesterday: "Yest.",
		no_yesterday: "No full day yet",
		yesterday_short: "Yesterday has only {n} quarters in the log (for instance because HA was off); the amounts are too low then.",
		cost_yesterday: "Cost yesterday",
		rp_title: "Repair a day",
		rp_intro: "A counter that jumped (a solar counter that came back with a far too high reading, for example) spoils the savings of that day. ZEPHYR can rebuild the day's quarters and calculate the savings again from that day.",
		rp_suspect: "The solar production of {date} does not look right ({kwh} kWh; the highest day of the 30 before: {highest} kWh). Calculate again?",
		rp_button: "Calculate this day again",
		rp_date: "Day",
		rp_counters: "Counters",
		rp_c_solar: "Solar",
		rp_c_grid: "Grid",
		rp_c_all: "Solar and grid",
		rp_import: "import",
		rp_export: "export",
		rp_mode: "Method",
		rp_m_statistics: "From Home Assistant's statistics",
		rp_m_estimate: "Estimate (solar only)",
		rp_confirm_statistics: "The quarters of {date} are rebuilt from Home Assistant's long-term statistics of the counters; quarters above the counter's limit count as a jump. The savings are calculated again from that day. This changes the stored log.",
		rp_confirm_estimate: "The solar values of {date} are replaced by an estimate from the same quarters of the days around it. The savings are calculated again from that day, and the day no longer counts for the solar forecast check. This changes the stored log.",
		rp_yes: "Yes, calculate again",
		rp_cancel: "Cancel",
		rp_busy: "Calculating…",
		rp_done: "{date} calculated again: {totals}.",
		rp_err_no_quarters: "The cost log has no quarters of that day.",
		rp_err_no_counters: "These counters are not set in Settings → Sources.",
		rp_err_no_statistics: "Home Assistant has no statistics of these counters for that day.",
		rp_err_estimate_solar_only: "Estimating is only possible for solar.",
		rp_err_bad_date: "Invalid date.",
		rp_err_no_connection: "No connection with Home Assistant.",
		rp_pick: "Pick a day",
		rp_other: "Another date…",
		rp_confirm: "It is right, don't report again",
		solar_from_sets: "Solar measured by the sets. If you also have an inverter with panels, choose its counter under",
		solar_from_sets_link: "Sources → Solar",
		use_title: "Use per appliance",
		use_consumer: "Appliance",
		use_cost: "Cost",
		use_rest: "Rest of the house",
		use_total: "Total",
		use_battery: "of which {kwh} from the battery",
		use_partial: "The meter missed part of this period.",
		use_note: "Cost per quarter: the use at that quarter's buy price, also when the power came from the battery or the sun. What the battery and the sun save is under savings. Rest of the house is what has no meter of its own.",
		tools: "Tools",
		tools_sub: "work out earlier days · repair a day",
		notes_sub: "how the savings are worked out",
		leg_unsure: "An hour or more estimated or missing",
		days_hint: "Point at or tap a day",
		day_est_q: "{t} estimated",
		day_miss_q: "{t} missing",
		hours: "{h} h",
		use_hourly_one: "1 day worked out per hour",
		use_hourly: "{n} days worked out per hour",
		pb_title: "Payback time",
		pb_basis_measured: "forecast, from the savings so far",
		pb_basis_export: "forecast, from your earlier export",
		pb_years: "years",
		pb_sub: "≈ {y} years and {m} months · around {ready}",
		pb_done: "Paid back",
		pb_of: "{done} of {total}",
		pb_per_year: "Savings per year",
		pb_purchase: "Purchase",
		pb_left: "Still to go",
		pb_months: "Savings per month",
		pb_measured: "measured",
		pb_expected: "expected (season)",
		pb_note_measured: "Measured since {since}; months without data are estimated from the season. The payback time counts from the start.",
		pb_note_export: "The battery has not counted long enough: forecast with {kwh} kWh, {eff} % efficiency and {export} kWh export per year from your meter.",
		pb_pending: "ZEPHYR is fetching your export of the past year; the forecast follows shortly.",
		pb_sub_nodate: "≈ {y} years and {m} months",
		pb_prev: "Previous year",
		pb_next: "Next year",
		pb_measured_sum: "measured {eur}",
		pb_expected_sum: "expected {eur}",
		pb_basis_measured_nnm: "forecast, from the savings so far, without net metering"
	},
	flow: {
		title: "Now",
		solar: "Solar",
		house: "House",
		airco: "of which {what} {w}",
		none: "none",
		balanced: "at zero",
		shadow_chip: "Shadow",
		s_idle: "Hardly any power is flowing now.",
		s_solar_house: "solar {w} to the house",
		s_solar_battery: "solar {w} to the battery",
		s_export: "{w} export",
		s_grid_house: "grid {w} to the house",
		s_grid_battery: "grid {w} to the battery",
		s_battery_house: "battery {w} to the house",
		grid: "Grid",
		grid_in: "Import",
		grid_out: "Export",
		charging: "Battery charging",
		delivering: "Battery delivering",
		battery: "Battery",
		estimated: "estimated",
		curtailed: "Curtailed to {pct} %",
		inverter_off: "Inverter off",
		export_blocked: "Export blocked"
	},
	stroom: {
		zero_title: "Zero on the meter today",
		zero_sub: "Time the meter stayed within ±{band} W of its target while ZEPHYR was steering",
		zero_empty: "ZEPHYR has not steered to zero yet today.",
		zero_shadow: "ZEPHYR is not steering (shadow): no score.",
		zero_good: "good · goal {goal}",
		zero_low: "below the goal of {goal}",
		zero_in: "within ±{band} W",
		zero_import: "import",
		zero_export: "export",
		zero_idle: "not at zero (charging, holding, shadow)",
		zero_strip: "Per 5 minutes: within the band, import, export or not at zero",
		zero_imported: "Imported while steering",
		zero_exported: "Exported while steering",
		zero_mean: "Mean deviation",
		routes_title: "Energy per route today",
		routes_sub: "Where the power came from and went, 00:00–{until} (estimated per quarter)",
		routes_none: "No closed quarter yet today.",
		src_solar: "Solar",
		src_grid: "Grid",
		src_battery: "Battery",
		to_house: "house",
		to_battery: "battery",
		to_grid: "grid",
		self_use: "Solar used yourself",
		own_source: "House use from own sources",
		grid_battery_price: "Grid → battery, avg price",
		airco_sub: "Counts in the house, but the battery does not feed it",
		airco_share: "{share} of the house use",
		airco_fed: "Fed by",
		airco_price: "Avg price",
		reg_title: "Regulation · last 10 minutes",
		reg_sub: "Whether ZEPHYR corrects fast enough and the battery does what it is asked",
		reg_empty: "No samples since the start yet.",
		reg_p1: "Grid meter against target (import +)",
		reg_battery: "Battery (+ charging, − delivering)",
		reg_ago: "−{m} min",
		reg_now: "now",
		reg_dev: "Grid meter against target",
		reg_sp: "asked of the battery",
		reg_bat: "battery actual",
		reg_idle: "not at zero",
		reg_shadow: "shadow: ZEPHYR is not steering",
		reg_recovery: "Recovery after a peak (median)",
		reg_seconds: "{s} s",
		reg_follow: "Battery follows, avg difference",
		reg_peaks: "Peaks > 150 W",
		devices_title: "Consumers today",
		devices_sub: "Per appliance with its own plug or meter (kWh, 00:00–now)",
		rest: "Rest of the house",
		airco_not_battery: "Not from the battery",
		airco_fed_line: "solar {solar} · grid {grid}",
		house_total: "House total",
		devices_hint: "Add appliances with a smart plug via Devices & services → ZEPHYR → Add appliance.",
		kind_airco: "Air con",
		kind_washer: "Washing machine",
		kind_dishwasher: "Dishwasher",
		kind_dryer_heat_pump: "Dryer",
		kind_dryer_condenser: "Dryer",
		kind_other: "Appliance",
		devices_all: "Show all {n} consumers",
		devices_less: "Show fewer",
		airco_not_battery_many: "Not from the battery",
		incomplete: "incomplete",
		incomplete_tip: "Part of today is from before this consumer was measured, so this figure is too low.",
		airco_blocked_at: "blocked at: {modes}",
		idle_small: "Quiet by small demand (24 h)",
		idle_small_v: "{d}, {kwh} from the grid, {n}×",
		hm: "{h} h {m} min",
		min: "{n} min",
		one_meter: "one meter",
		unit_heating: "{name} heating",
		unit_cooling: "{name} cooling",
		unit_on: "{name} on",
		unit_idle: "{name} idle",
		unit_off: "{name} off",
		kind_heat_pump: "Heat pump",
		outdoor_note: "power measured at the outdoor unit, together with {names}",
		kind_ev: "Charge point",
		kind_quooker: "Quooker",
		rename: "Change name",
		give_name: "Give it a name",
		own_power_meter: "Power meter",
		meter_gone: "away"
	},
	appl: {
		title: "Plan appliances",
		running: "Running now",
		today: "today",
		tomorrow: "tomorrow",
		calculating: "working out the best start…",
		tap: "Tap to plan",
		per_run: "~{euro} per run",
		start: "start",
		and: "and",
		after_wash: "after the washing",
		cheaper: "{euro} cheaper than now",
		tap_plan: "Plan",
		tap_more: "Plan one more",
		runs_one: "1 run",
		runs: "{n} runs",
		tap_max: "At most {n} planned; ✕ clears the last one",
		clear_one: "Clear the planned run",
		clear_last: "Clear the last planned run"
	},
	house: {
		title: "Now",
		sub: "Power in and around the house",
		roof: "Solar panels (roof)",
		shed_solar: "Solar panels (shed)",
		battery: "Battery",
		charging: "Charging",
		delivering: "Delivering",
		idle: "Idle",
		ev: "Charger",
		grid: "Grid",
		import: "Import",
		export: "Export",
		rest: "Other",
		sun: "Solar",
		production: "(production)",
		charging_l: "(charging)",
		delivering_l: "(delivering)",
		idle_l: "(idle)",
		consumers: "Consumers",
		house: "(house)",
		ev_sub: "(electric car)",
		import_l: "(import)",
		export_t: "Grid → zero",
		export_l: "(export)",
		home: "House",
		total: "Total",
		rest_of: "of which other",
		to_battery: "→ battery",
		to_house: "→ house",
		to_grid: "→ grid",
		src_sun: "Sun",
		src_batt: "Battery",
		src_grid: "Grid",
		dst_house: "house",
		dst_battery: "battery",
		dst_grid: "grid",
		shed_short: "Shed",
		roof_short: "Roof",
		import_t: "Import",
		export_t2: "Export",
		grid_zero: "At zero",
		roof_box: "Solar panels roof",
		shed_box: "Solar panels shed",
		not_from_battery: "not from the battery",
		shared_meter: "shared meter",
		shared_with: "together with {name}",
		measured_shadow: "Shadow mode: measured, what really happens now. Plan → Now shows what ZEPHYR would do.",
		battery_sets: "Battery · {n} sets",
		sets_n: "{n} sets",
		empty: "Empty",
		empty_l: "(empty)",
		full: "Full",
		full_l: "(full)"
	},
	picture: {
		title: "Picture on Power",
		default: "Default house",
		own: "Own picture",
		note: "Your picture stays in your own Home Assistant. JPG, PNG or WebP; ZEPHYR scales it down before uploading.",
		pick: "Pick an item and tap the picture: first where its box goes, then where its line connects.",
		step_box: "Tap where the box of {item} goes.",
		step_point: "Tap where the line of {item} connects.",
		hide: "Hide",
		show: "Show",
		reset: "Place again",
		replace: "Other picture",
		delete: "Remove picture",
		uploading: "Uploading…",
		error: "Upload failed: {msg}",
		unplaced: "Not placed yet",
		hidden: "Hidden",
		default_sub: "3 storeys",
		alt: "Alternative house",
		alt_sub: "2 storeys",
		old: "Old house",
		old_sub: "the picture until now",
		own_sub: "upload and place",
		schema: "Diagram",
		schema_sub: "without a picture",
		schema_note: "The diagram shows sun, grid, battery and charger around the house, without a picture. Each consumer's floor is kept for when you pick a house again.",
		alt_note: "In the alternative house, what is in the Attic shows on the 1st floor; the choice per consumer is kept.",
		battery_types: "Battery types in the picture",
		battery_types_auto: "Automatic",
		battery_types_on: "Always",
		battery_types_off: "Never",
		battery_types_hint: "Automatic: with one set its type (SolarFlow 2400 AC+ + 1 × AB3000L), with more sets only Battery with the number of sets. The full type is in the tooltip.",
		sets_solar: "Panels of the sets",
		sets_solar_shed: "On the shed",
		sets_solar_roof: "On the roof",
		sets_solar_hint: "Where the sets' panels are in the picture.",
		sets_solar_none: "None"
	},
	version: {
		update: "Update {latest}",
		busy: "Updating…",
		update_title: "Update ZEPHYR to {latest}?",
		update_text: "Now: {running}. Marketplace installs the new version. Home Assistant must restart afterwards; until then {running} keeps running.",
		update_do: "Update",
		notes: "What's new",
		update_other: "v{running} · update {latest}",
		restart: "Restart needed",
		restart_title: "Restart Home Assistant?",
		restart_text: "Version {installed} is installed, but {running} is still running. After a restart of Home Assistant, {installed} runs.",
		restart_do: "Restart",
		restart_other: "v{running} · restart needed"
	},
	selfuse: {
		title: "Own-use measurement",
		intro: "Measures how much the set itself uses in standby and awake at 0 W. Takes about 2 hours. Do it in the evening, without sun, with the battery between 30 and 80 %.",
		blocked: {
			mode: "Set the mode to Standby.",
			busy: "A measurement or test is already running.",
			no_sets: "No set reachable.",
			other: "Cannot start now."
		},
		to_standby: "Mode to Standby",
		per_phase: "Duration per phase",
		min: "{n} min",
		hm: "{h} h {m} min",
		total: "About {d} in total.",
		start: "Start measurement",
		again: "Measure again",
		phase_n: "Phase {n} of 2",
		phase: {
			standby: "Standby",
			awake: "Awake at 0 W"
		},
		left: "{phase} left in this phase · {total} left in total",
		started: "Started at {time}. Refreshes every 15 s.",
		set: "{n} · {when}",
		standby: "Standby: {w}",
		awake: "Awake at 0 W: {w}",
		extra_pre: "Awake costs",
		extra: "{w} extra",
		per_day: "(≈ {kwh} kWh per day)",
		packs: "Measured from the battery: {s} / {a}.",
		diverge: "The two measurements disagree; measure again.",
		attempt: "Last attempt stopped: {reason} ({when}).",
		attempt_kept: "The result above stays.",
		stop_btn: "Stop",
		stop: {
			live: "live control on",
			mode: "mode changed",
			solar: "sun",
			offline: "set offline",
			user: "stopped",
			restart: "restart",
			other: "unknown reason"
		},
		used: "Used in the plan: {w}",
		how_measured: "measured",
		how_anchors: "estimated between full batteries, {n} periods",
		how_days: "estimated from {n} whole days",
		used_none: "No estimate yet: it needs at least 3 periods between full batteries or 3 whole days.",
		show_periods: "Periods",
		show_days: "Days",
		period_row: "{h} h · {w} W",
		period_full: "between full batteries",
		period_empty: "between empty batteries",
		day_row: "{kwh} kWh in {h} h",
		recalibrated: "after calibration",
		no_data: "The measurement gave only zeros; the set does not report its own use. ZEPHYR estimates it from the energy balance.",
		how_both: "estimated from {p} periods ({a} W) and {d} days ({dw} W)",
		not_counted: "does not count",
		not_counted_first_day: "does not count: first day",
		not_counted_outlier: "does not count: outlier",
		how_model: "what this model uses at rest, until ZEPHYR measured or learned it itself"
	},
	aircos: {
		remove: "remove",
		floor_there: "Choose an air conditioner's floor at Large consumers.",
		errors: {
			required: "Choose an energy counter.",
			bad_unit: "Not W, kW, A or mA: choose a power or current sensor.",
			not_found: "Entity not found.",
			not_climate: "Choose a climate entity.",
			entity_missing: "Entity not found.",
			entity_domain: "Wrong kind of entity.",
			heating_limit: "Between {min} and {max} °C.",
			not_weather: "Choose a weather entity.",
			cooling_limit: "Between {min} and {max} °C."
		},
		weather: "Weather forecast",
		weather_auto: "Automatic ({name})",
		weather_hint: "For the expected outdoor temperature, and without an own sensor also for learning.",
		kinds: {
			airco: "Air conditioner",
			heat_pump: "Heat pump",
			other: "Other",
			ev: "Charge point",
			quooker: "Quooker"
		},
		kinds_head: {
			heat_pump: "Heat pumps",
			airco: "Air conditioners",
			other: "Other",
			ev: "Charge points",
			quooker: "Quookers"
		},
		kind_text_other: "Consumer",
		n_consumers: "{n} consumers",
		sets_breaker_no: "No",
		sets_breaker_L1: "L1",
		sets_breaker_L2: "L2",
		sets_breaker_L3: "L3",
		sets_breaker_all: "3-phase",
		sets_breaker_hint: "The sets give this consumer priority: they only charge with what the breaker leaves.",
		sets_breaker_meter: "Needs a power sensor.",
		large: "large consumers",
		large_cap: "Large consumers"
	},
	bill: {
		title: "Energy bill · {period}",
		sub_month: "Roughly what your electricity bill will be this month, fixed costs included. Future use is estimated.",
		sub_year: "Only what ZEPHYR measured or worked out: from {date}.",
		period: "Period of the bill",
		month: "Month",
		year: "Year",
		expected: "expected for {month}",
		expected_cap: "Expected for {month}",
		follows: "expectation follows after the first 3 days of the month",
		ask_fixed: "Fill in your fixed costs per month to see the expected bill (standing charge and grid operator minus the energy tax reduction; on your annual statement or in your contract).",
		to_tariffs: "To Settings → Tariffs",
		leg_sofar: "so far {v}",
		leg_rest: "rest of the month {v}",
		leg_fixed: "fixed costs {v}",
		sofar_rest: "Electricity this month so far {sofar} · rest of the month {rest}",
		without_battery: "Without battery",
		without_both: "without battery and solar",
		worth: "The battery is expected to save this month",
		worth_neg: "Without the battery this month would be expected to be cheaper, by",
		ask_advance: "Fill in your monthly advance payment to compare the bill with it.",
		advance_lower: "Advance {advance} per month → this month expected {diff} lower.",
		advance_higher: "Advance {advance} per month → this month expected {diff} higher.",
		advance_only: "Advance {advance} per month; the comparison follows with the expectation.",
		row_sofar: "Electricity so far",
		row_sofar_sub: "{from} – {to}, import − export, incl. VAT",
		row_sofar_today: "today, import − export, incl. VAT",
		row_rest: "Rest of the month",
		row_rest_sub: "{n} more days × avg {mean} per day (last {days} days)",
		row_rest_none: "no full day yet to estimate from",
		row_fixed: "Fixed costs",
		row_fixed_sub: "standing charge and grid operator − energy tax reduction",
		row_capacity: "Capacity tariff",
		row_capacity_sub: "average monthly peak {kw} kW, incl. VAT",
		row_fixed_year: "from the log, per day",
		not_filled: "not filled in",
		row_kwh: "Imported / exported so far",
		row_kwh_sub: "from the grid",
		year_incl: "so far, incl. fixed costs",
		no_year_expect: "No expectation for the year: use differs too much per season to estimate a year from a few months.",
		row_energy: "Electricity",
		total: "Total"
	},
	sp: {
		title: "Small power",
		intro: "In about 10 minutes ZEPHYR tests whether your set reaches small powers (150 W down to 30 W delivering, 100 and 50 W charging). Turn off your other controller first. Some power goes out of and into the battery; the cost is negligible. Run it while the house load is steady: no dishwasher, washing machine, oven or 3D printer on. If the load jumps more than 200 W, ZEPHYR does that step again (at most twice) and stops after that.",
		start: "Start measurement",
		again: "Measure again",
		cost: "± 10 min · 1 flash write",
		stop: "Stop",
		step: "Step {n} of {of}",
		live: "Asked {asked}, reached {got}",
		pause: "Briefly at 0 W between two steps…",
		deliver_w: "{w} W delivering",
		charge_w: "{w} W charging",
		refused: "The measurement cannot start now:",
		why: {
			live: "Measuring works only in shadow mode. Set ZEPHYR to Shadow, start the measurement (± 10 min), then set it back to Active.",
			set_error: "The set reports an error.",
			soc: "The battery must be between 30 and 80 % (now {v} %).",
			solar: "Solar is coming in on the set; measure after sunset.",
			low_use: "Use is too low ({v} W); power would be exported. Try when more is on.",
			p1: "The grid meter does not report.",
			foreign: "Something else still controls the set. Turn that off first (Zendure app/HEMS or an automation).",
			busy: "A test is already running.",
			flash: "Too many flash writes in the last hour; try later.",
			no_sets: "No set is online.",
			offline: "A set is offline.",
			fault: "The set reports an error."
		},
		last: "Last measurement · {when}",
		done: "done",
		aborted: {
			foreign: "aborted: other controller",
			p1: "aborted: the grid meter did not report",
			jump: "aborted: use jumped",
			soc: "aborted: battery too full or too empty",
			set_error: "aborted: set error",
			restart: "aborted: restart",
			stop: "stopped",
			offline: "aborted: set offline",
			error: "aborted: error"
		},
		col_asked: "Asked",
		col_got: "Reached",
		col_ok: "Steady",
		col_eff: "Efficiency",
		yes: "yes",
		no: "no",
		proposal: "Proposal:",
		prop_deliver: "deliver from {w} W",
		prop_deliver_none: "deliver: no low step reached",
		prop_charge: "charge from {w} W",
		prop_charge_none: "charge: no low step reached",
		no_proposal: "No proposal: no low step was steady enough.",
		passive: "During normal use",
		passive_intro: "Whenever a small limit is set (also by another controller), ZEPHYR counts whether the set reaches it. Last 30 days.",
		dir: {
			deliver: "Delivering",
			charge: "Charging"
		},
		band_cell: "{n}× · {pct} % reached",
		col_band: "Band",
		left_step: "{t} left",
		left_total: "{t} left in total",
		pause_short: "pause at 0 W",
		aborted_jump: "aborted: use jumped ({before} → {after} W at {at} s)",
		prop_partial: "(lower not tested).",
		redone: "{n}× a step done again after a jump in the house load.",
		per_set: "per set: {values}",
		not_started: "set {n} does not start at {w} W",
		by_set_meter: "checked with the set's own meter"
	},
	card: {
		now: "Now",
		tomorrow_at: "after 13:00",
		not_loaded: "ZEPHYR is not loaded.",
		sets_title: "Battery",
		sets_sub: "{sets} sets · {packs} batteries · {kwh} kWh",
		delivering: "delivering",
		charging: "charging",
		idle: "idle",
		cycles: "Cycles",
		cycles_n: "{n} cycles",
		offline: "Offline",
		pack: "Battery {n}",
		name_prices: "ZEPHYR prices and plan",
		desc_prices: "Prices, plan and battery charge, as in the ZEPHYR panel.",
		name_sets: "ZEPHYR sets",
		desc_sets: "Power, charge per battery and cycles per set.",
		opt: {
			title: "Title (empty = default)",
			period: "Period",
			lane: "Lane with actions",
			height: "Chart height",
			packs: "Batteries per set",
			buttons: "Buttons today/tomorrow/48 h",
			group_content: "Content",
			group_look: "Look",
			labels: "Labels in the chart (highest, lowest, day)",
			now_marker: "Now marker",
			axis: "Prices on the left",
			soc: "SOC line",
			summary: "Summary above the chart",
			legend: "Legend",
			colors: "Bar colours",
			colors_price: "Price (low, normal, high)",
			colors_action: "Planned action",
			colors_mono: "One colour",
			compact: "Compact (the chart only, without labels, prices, summary, legend and SOC line)",
			next: "Next step of the plan",
			tap: "On click",
			tap_expand: "Expand",
			tap_panel: "Open the ZEPHYR panel",
			tap_none: "Nothing",
			hide_zero: "Hide rows at 0 W",
			note: "Note at the bottom (e.g. airco)",
			sell: "Export price",
			sell_split: "In the bar (lower part)",
			sell_line: "As a line",
			sell_off: "Hide"
		},
		prices_short: "Prices",
		now_short: "now",
		today_short: "today",
		tomorrow_short: "tomorrow",
		sets_sub_1: "1 set · {packs} batteries · {kwh} kWh",
		state_del: "Delivering",
		state_chg: "Charging",
		state_idle: "Idle",
		ov_use: "Use",
		ov_sun: "Sun",
		ov_battery: "Battery",
		ov_grid: "Grid",
		ov_sun_rest: "{kwh} still expected",
		ov_import: "import",
		ov_export: "export",
		ov_sets: "{n} sets",
		ov_empty_at: "empty ± {time}",
		ov_full_at: "full ± {time}",
		ov_next: "Next step",
		ov_price_now: "power now {price}",
		ov_act_charge: "charge",
		ov_act_hold: "hold",
		ov_act_deliver: "deliver",
		ov_act_export: "export",
		ov_act_hold_export: "hold for export",
		x_close: "Close",
		x_est: "(est.)",
		x_until: "until {time}",
		x_at: "at {time}",
		x_low_today: "Lowest today",
		x_high_today: "Highest today",
		x_avg_today: "Average today",
		x_avg_tomorrow: "tomorrow {price}",
		x_tomorrow_at: "tomorrow after 13:00",
		x_spread: "Price difference",
		x_pays_from: "charging pays from {price}",
		x_cheapest: "Cheapest hours",
		x_dearest: "Dearest hours",
		x_battery_does: "What the battery does",
		x_no_blocks: "No actions planned",
		x_prices_title: "Electricity prices",
		x_prices_note: "Prices per quarter, all-in.",
		x_prices_note_known: "Prices per quarter, all-in. Tomorrow known since {time}.",
		x_open_plan: "Open the plan",
		x_charge: "Charge",
		x_power: "Power",
		x_empty: "Empty",
		x_full: "Full",
		x_at_this_power: "at this power",
		x_eff: "Efficiency",
		x_eff_week: "this week",
		x_eff_meter: "this week, meter",
		x_kwh_of: "{kwh} kWh of {cap}",
		x_limits: "Limits",
		x_limits_w: "charge {charge} · deliver {deliver}",
		x_days_of: "({n} of 7 days)",
		x_last_full: "Last full",
		x_temp: "Temperature",
		x_yesterday: "yesterday",
		x_eff_grey: "Efficiency in grey: too few days measured yet.",
		x_open_sets: "Open the sets",
		x_soc_title: "Charge, today and tomorrow",
		x_max: "max {pct}",
		x_min: "min {pct}",
		x_measured: "measured",
		x_planned: "plan"
	},
	fq: {
		title: "Price forecast",
		ahead: "Days ahead",
		day: "Day {n}",
		sub: "Per source, day {n} ahead, over the last 14 days. Green = better.",
		rank_corr: "Order (rank correlation)",
		cheap_hit: "8 cheapest quarters hit",
		dear_hit: "8 most expensive quarters hit",
		level_bias: "Level (mean offset)",
		mean_error: "Mean error",
		mean_error_anchored: "Error after adjusting",
		band: "Inside the band (raw → calibrated)",
		choice: "Choice:",
		advice: "{name} is better ({why}). ZEPHYR does not switch by itself.",
		no_advice: "no advice yet, {n} of the {of} days with both sources.",
		anchor_hint: "If the error after adjusting is lower for day 1 and 2, turn on adjusting in Settings → Sources.",
		offset: "{name} is ± {amount} {dir} in every quarter: looks like {part}. There is a repair message in Home Assistant.",
		too_high: "too high",
		too_low: "too low",
		part: {
			energy_tax_incl_vat: "the energy tax incl. VAT",
			energy_tax: "the energy tax",
			vat_on_market: "VAT on the market price"
		},
		why: {
			suspect_offset: "the other has a fixed offset",
			rank_corr: "better order",
			level_bias: "better level",
			mean_error: "smaller error"
		},
		in_plan: "In the plan:",
		in_plan_none: "no forecast"
	},
	meter: {
		title: "Meter (optional)",
		on: "on",
		intro: "A plug or sub meter in front of this set, such as a HomeWizard Energy Socket. ZEPHYR then works out the efficiency from what really goes in and out at the socket, stand-by included.",
		power: "Power",
		mode_none: "None",
		mode_signed: "One sensor",
		mode_split: "Two sensors",
		power_entity: "Power sensor",
		power_in: "Charging power",
		power_out: "Delivering power",
		invert_label: "Invert the sign (the meter counts delivering as positive)",
		energy_in: "Energy in (charging)",
		energy_out: "Energy out (delivering)",
		choose: "Choose a sensor",
		none: "None",
		check: {
			save_first: "Save to check.",
			power_ok: "Matches the set: meter {meter}, set {set} ({pct} %).",
			power_idle: "The set is not charging or delivering: nothing to compare yet (meter {meter}).",
			power_sign: "Sign the wrong way round? Meter {meter}, set {set}. Turn on Invert the sign.",
			power_mismatch: "Off for 10 minutes: meter {meter}, set {set} ({pct} %).",
			power_unit: "Not a power in W or kW.",
			power_state_class: "Not a measurement (state_class measurement).",
			power_unavailable: "Unavailable.",
			energy_ok: "kWh, increasing total · history since {since}",
			energy_ok_looking: "kWh, increasing total · looking up the history…",
			energy_unit: "Not an energy in kWh or Wh.",
			energy_state_class: "Not an increasing total (state_class total_increasing).",
			energy_unavailable: "Unavailable.",
			power_sign_off: "Sign the wrong way round? Meter {meter}, set {set}. Turn off Invert the sign."
		}
	},
	reserve: {
		title: "Reservation",
		close: "Close",
		help: "Does the car charge at a fixed time (planned in the car or the charge point)? Put it here and ZEPHYR plans the battery around it.",
		from: "From",
		to: "To",
		power: "Power",
		measured: "highest measured: {w}",
		battery: "The battery in this time",
		battery_free: "Free",
		battery_no_charge: "No charging from the grid",
		battery_hold: "Hold",
		battery_limit: "Limit to … W",
		hold_hint: "Without a meter on the charge point ZEPHYR sees the car as house use: choose Hold, or the battery may feed the car.",
		conflict: "Above the grid limit from {start} to {end}: the car and the house together exceed the maximum grid import.",
		save: "Save",
		clear: "Clear",
		tile_add: "+ reservation",
		tile_on: "reserved {from}–{to}",
		err_block_order: "The end is before the start.",
		err_deadline_past: "This time has passed.",
		err_battery_limit_value: "Fill in a power for Limit.",
		open: "Reservation…",
		planned: "Planned {from}–{to} ({kwh}, {cost}).",
		battery_now: "The battery in this time: {battery}.",
		cheaper: "Cheaper: {from}–{to} ({cost}, {saving} less)",
		cheaper_solar: ", of which {kwh} solar",
		take: "Take it",
		conflict_w: "{start}–{end} together with the house {w} above the grid limit.",
		tile_conflict: "Clashes with the grid limit",
		tile_cheaper: "{saving} cheaper possible",
		limit_total: "all sets together",
		limit_per_set: "per set",
		limit_per_set_hint: "per set, ±{a} A on the set's phase",
		limit_now_set: "max. {w} per set",
		limit_now_total: "max. {w} for all sets together",
		shifted_one: "moved along 1 day",
		shifted: "moved along {n} days"
	},
	consumers: {
		intro: "Everything with its own meter: appliances, air conditioners, the charger, the water heater.",
		add: "Add",
		pick_kind: "Choose the kind",
		by_control: "via ZEPHYR Control",
		kinds: {
			dishwasher: "Dishwasher",
			washer: "Washing machine",
			dryer_condenser: "Condenser dryer",
			boiler_electric: "Electric water heater",
			boiler_heatpump: "Heat pump water heater",
			airco: "Air conditioner",
			heat_pump: "Heat pump",
			ev: "Charger",
			quooker: "Quooker",
			other: "Other",
			dryer_heat_pump: "Heat pump dryer"
		},
		name: "Name",
		kind: "Kind",
		climate: "Climate",
		how: "How",
		when: "When",
		block_plan: "Planning",
		block_battery: "From the battery",
		block_forecast: "Forecast",
		block_grid: "Grid",
		plan_mode: {
			none: "Not planned",
			run: "Per run",
			energy: "kWh per day",
			external: "External"
		},
		time_mode: {
			ready: "Ready at",
			start: "Start at",
			cheapest: "As cheap as possible"
		},
		time_hint: {
			ready: "ZEPHYR picks the cheapest start that finishes in time.",
			start: "A fixed start: ZEPHYR counts on it but picks nothing.",
			cheapest: "The cheapest start within 24 hours.",
			window: "ZEPHYR picks the cheapest start between {from} and {time}, also across midnight. Planned earlier, it waits until {from}."
		},
		energy_when: {
			cheapest: "Cheapest hours per day",
			ready: "Hot at …"
		},
		energy_hint: {
			cheapest: "ZEPHYR gives power in the cheapest hours; the thermostat decides whether it heats.",
			ready: "The water must be hot at these times; the energy per day is split over them."
		},
		add_time: "time",
		kwh_per_day: "Per day",
		power: "Power",
		learned_value: "learned: {v}",
		interruptible: "May be interrupted",
		after_washer: "After the wash of",
		not_after: "none",
		switch: "Switch",
		switch_by_zephyr: "ZEPHYR switches the plug",
		switch_warn: "ZEPHYR switches {entity} on and off itself following the plan. Turn off any other automation for this appliance, or they will switch against each other.",
		switch_off_run: "Off: start advice only. On: ZEPHYR turns the plug on at the planned time.",
		switch_off_energy: "Off: advice only, and the entities for your own automation.",
		not_from_battery: "Not from the battery",
		from_battery: "From the battery",
		per_mode: "not when {modes}",
		not_battery_at: "Not from the battery when",
		modes: {
			heat: "Heating",
			cool: "Cooling",
			dry: "Drying",
			fan_only: "Fan",
			heat_cool: "Heat/cool",
			auto: "Auto"
		},
		no_mode_hint: "No mode chosen: the air conditioner may always run from the battery (it counts as house use).",
		forecast: {
			learn: "Learn",
			outdoor: "Outdoor temperature",
			irregular: "Do not predict"
		},
		learn_days: "learning · {n} days",
		heating_limit: "Heating limit",
		irregular_needs: "Do not predict only works with not from the battery.",
		sets_breaker: "On the sets' breaker",
		breaker: {
			none: "No",
			L1: "L1",
			L2: "L2",
			L3: "L3",
			all: "3-phase"
		},
		breaker_sum: {
			none: "not on the sets' breaker",
			on: "on the breaker ({phase})"
		},
		breaker_needs: "Needs a power sensor.",
		needs_hint: "{choice} needs {what}.",
		need: {
			power_meter: "a power meter",
			energy_meter: "an energy meter",
			climate_entity: "a climate entity",
			weather: "a weather entity"
		},
		chip_run_ready: "Per run · ready at {time}",
		chip_run_start: "Per run · start {time}",
		chip_run_cheapest: "Per run · as cheap as possible",
		chip_energy_cheapest: "Cheapest hours",
		chip_energy_ready: "Hot at {time}",
		chip_external: "External",
		chip_not_battery: "Not from the battery",
		chip_modes: "Not from the battery: per mode",
		chip_outdoor: "Outdoor temperature",
		chip_irregular: "Irregular",
		chip_breaker: "On the breaker",
		chip_switch: "ZEPHYR switches",
		take_defaults: "Use the defaults of {kind}?",
		take: "Yes, use them",
		keep: "No, keep",
		learned_lost: "What ZEPHYR learned about {name} ({what}) starts over.",
		lost_runs: "{n} runs",
		lost_days: "{n} days",
		save: "Save",
		cancel: "Cancel",
		remove: "Remove",
		remove_confirm: "Remove {name}?",
		err: {
			needs_meter: "This choice needs a meter.",
			owned_by_control: "This consumer belongs to ZEPHYR Control; remove it there.",
			invalid: "A field is not right ({field}).",
			not_found: "Not found: {field}.",
			not_for_kind: "Not possible for this kind.",
			merged: "Already merged.",
			not_duplicate: "These two do not share a meter."
		},
		power_meter: "Power meter",
		energy_meter: "Energy counter",
		floor: "Place in the picture",
		floor_auto: "automatic",
		outside: "Outside",
		duplicate: "{name} is in the list twice, with the same meter. Merge?",
		duplicate_hint: "You keep one consumer per run (with start advice), with the choices of {other} such as not from the battery. What ZEPHYR learned about both stays.",
		merge: "Merge",
		remove_merged: "{name} is removed completely, the merged meter too.",
		merged_meter: "Merged: this counter belongs to the meter inside it. Remove takes that away too.",
		groups: {
			white: "Washing and drying",
			climate: "Heating and cooling",
			water: "Hot water",
			ev: "EV charger",
			other: "Other"
		},
		order: "Order",
		order_done: "Done",
		order_hint: "Drag a consumer within its group, or use the arrows. The arrows at a heading move the whole group.",
		up: "up",
		down: "down",
		no_meter: "No meter",
		pick_meter: "Search by name or id…",
		no_hits: "Nothing found. Try Show all sensors.",
		all_sensors: "Show all sensors",
		fitting_sensors: "Only fitting sensors",
		reloading: "ZEPHYR is reloading…",
		meter_kind: {
			power: "Power meter",
			energy: "Energy counter",
			voltage: "Voltage",
			climate: "Climate entity",
			switch: "Switch",
			duration: "Duration sensor"
		},
		meter: "Meter",
		not_counted: "Not counted: {name} measures the same.",
		not_counted_long: "{name} measures the same device. ZEPHYR counts that one and not this one, so the use is not counted twice. If this is a duplicate, remove one.",
		control_note: "Belongs to ZEPHYR Control: change or remove it there.",
		control_gone_note: "Belongs to ZEPHYR Control, but ZEPHYR Control is not loaded. If you no longer use it, you can remove it here anyway.",
		remove_anyway: "Remove anyway",
		remove_anyway_confirm: "{name} belongs to ZEPHYR Control. Remove anyway? If you turn Control on again later, it can register it again.",
		not_before: "Not before",
		not_before_on: "earliest start",
		chip_run_window: "Per run · {from}–{time}",
		gone: "{what} not found in Home Assistant: choose another sensor, or remove the consumer.",
		gone_one: "This sensor is not (or no longer) in Home Assistant.",
		run_kwh: "kWh per programme",
		run_minutes: "Duration",
		minutes: "min",
		run_default: "{v} (default)",
		run_profile_hint: "Without a meter ZEPHYR plans with these values. Empty = the kind's default. The programme starts at the planned time: set a delayed start in the appliance's app, or let ZEPHYR Control start it.",
		run_profile_hint_learn: "ZEPHYR learns the programme from the meter. Until then it plans with these values; empty = the kind's default.",
		chip_profile_learned: "Programme learned",
		chip_profile_filled: "Programme filled in",
		chip_profile_default: "Programme default",
		extra_power: "Extra power meter",
		extra_power_add: "extra power meter",
		extra_power_remove: "Remove this meter",
		extra_power_help: "For example a backup heater next to the compressor. ZEPHYR adds them up. Only sensors in W or kW.",
		extra_power_err: {
			in_use: "This sensor already belongs to another consumer.",
			not_power: "Choose a sensor in W or kW.",
			not_found: "This sensor does not exist in Home Assistant (any more)."
		},
		duration_entity: "Duration from entity",
		duration_entity_hint: "Optional. A sensor with the chosen program's duration, or the time it will be done (e.g. from Home Connect). ZEPHYR reads it when you plan, so choose the program first. Without a value: what ZEPHYR learned."
	},
	elsewhere: {
		title: "Also in other integrations",
		sub: "Live control only works when no other integration controls the sets. If one sends anything after all, ZEPHYR goes back to shadow mode.",
		set_1: "set {sets}",
		set_n: "sets {sets}",
		Set_1: "Set {sets}",
		Set_n: "Sets {sets}",
		state: {
			blocks: "blocks live",
			acked: "only reads (confirmed)",
			auto: "only reads (Operation is off)"
		},
		confirm: "{name} only reads",
		withdraw: "Withdraw confirmation",
		cancel: "Cancel",
		ask_title: "Does {name} only read?",
		ask_text: "{sets} {verb} also in {name}. Only confirm this if {name} does not control the sets, for example because it is on standby.",
		ask_watch: "ZEPHYR keeps watching: if {name} sends anything to a set after all, ZEPHYR goes back to shadow mode and this confirmation lapses.",
		ask_yes: "Yes, {name} only reads",
		blocker: "{sets} {verb} also in {name}.",
		verb_1: "is",
		verb_n: "are",
		withdrawn_live: "{name} blocks live again; ZEPHYR goes to shadow mode."
	},
	ws_errors: {
		set_min_above_general: "A set's own minimum must be above the general minimum of {general} %.",
		set_max_range: "A set's own maximum must be below the general maximum of {general} % and at least {bottom} %.",
		set_one_in_use: "At least one set stays in use.",
		appliance_name_empty: "Give the appliance a name.",
		appliance_name_long: "The name {name} is too long (at most 40 characters).",
		appliance_name_taken: "The name {name} is already in use.",
		offgrid_shadow: "ZEPHYR writes nothing in shadow mode.",
		offgrid_not_supported: "This set has no off-grid socket, or cannot be reached.",
		offgrid_flash_limit: "The set's flash limit is reached; the socket is not switched. Try again later.",
		offgrid_not_sent: "The set did not take the command; the socket is not switched.",
		charge_max_shadow: "ZEPHYR writes nothing in shadow mode.",
		charge_max_not_supported: "The set is not reachable, or this model's maximum is not known.",
		charge_max_too_high: "That is more than this model can take.",
		charge_max_flash_limit: "The set's flash limit is reached; the limit was not changed. Try again later.",
		charge_max_not_sent: "The set did not take the command; the limit was not changed."
	}
}, tt = {
	nl: {
		menu: {
			label: "Hoofdmenu",
			plan: "Plan",
			sets: "Sets",
			battery: "Accu",
			settings: "Instellingen",
			diagnostics: "Diagnose",
			savings: "Besparing",
			stroom: "Stroom",
			sidebar: "Menu van Home Assistant"
		},
		header: {
			live: "Actief",
			shadow: "Schaduw",
			live_title: "ZEPHYR stuurt de accu",
			shadow_title: "ZEPHYR stuurt de accu niet"
		},
		mode: {
			standby: "Stand-by",
			zero_meter: "Nul op de meter",
			fast_charge: "Snel laden",
			fast_discharge: "Snel ontladen",
			dynamic_forecasting: "Dynamische planning"
		},
		action: {
			standby: "Stand-by",
			charge: "Laden",
			deliver: "Leveren",
			hold: "Vasthouden",
			hold_export: "Vasthouden, zon naar het net",
			export: "Terugleveren",
			blocked: "Geblokkeerd",
			calibration: "Kalibratie",
			empty: "Leeg",
			full: "Vol"
		},
		now: {
			title: "Nu",
			waiting: "Wacht op de eerste meting…",
			shadow_note: "Schaduwmodus: je ziet wat ZEPHYR zou doen, maar de accu wordt niet aangestuurd.",
			p1_import: "Net · afname",
			p1_export: "Net · teruglevering",
			p1_zero: "Net",
			p1_computed: "Berekend",
			p1_measured: "gemeten",
			p1_computed_hint: "Berekend: wat de meter zou tonen als ZEPHYR stuurde. Gemeten nu: {measured}.",
			curtail_shadow: "Zou nu afknijpen naar {pct} % (schaduwmodus: schrijft niets).",
			p1_measured_both: "gemeten: net {grid}, accu {battery}",
			curtail_title: "Afgeknepen (lage terugleverprijs)",
			curtail_sets: "Zendure-set",
			curtail_no_export: "levert niet terug",
			curtail_off: "uit",
			curtail_pct: "op {pct} %",
			curtail_off_zephyr: "uit (door ZEPHYR)",
			curtail_starting: "start weer op…"
		},
		battery: {
			title: "Accu",
			of: "{energy} van {capacity}",
			limits: "Grenzen {min}–{max} %",
			buffer: "buffer {value} %",
			sets: "{online} van {total} sets online",
			set: "1 set",
			set_offline: "set offline",
			unknown: "Nog geen gegevens van de set",
			rte_title: "Rendement (laden + leveren): geleverd ÷ geladen, met de verandering in SOC verrekend, over de laatste 7 dagen (of minder als het kostenlogboek korter loopt). Zelfde als op het scherm Accu.",
			eta_empty: "Leeg over",
			eta_full: "Vol over",
			eta_hm: "±{h} u {m} min",
			eta_m: "±{m} min",
			eta_days: "±{d} dagen",
			eta_title: "Bij het vermogen van nu, tot de ondergrens (met buffer) of de bovengrens. Een schatting: het vermogen verandert met het verbruik en het plan.",
			rte_label: "Rendement",
			rte_meter_title: "Meter: wat er aan het stopcontact in en uit ging, inclusief stand-by. Set: wat de set zelf meldt, met de verandering in SOC verrekend. Het verschil is vooral het eigen verbruik in rust.",
			usable_title: "Wat de sets nog kunnen leveren: de lading boven het minimale laadpercentage, maal het rendement van leveren. Wat aan het stopcontact uitkomt; de buffer telt hier mee.",
			stored_cost_partial: "over {kwh}",
			stored_cost_title: "Wat de energie in de accu gekost heeft, uit het kostenlogboek (elk kwartier bijgewerkt). Uit het net geladen telt tegen de all-in prijs van dat kwartier, zonne-overschot tegen de terugleverprijs die je misliep. Geladen: de gemiddelde prijs per kWh die erin ging. Verlies verandert die niet; het kostenlogboek boekt het als verlies. Bij leveren gaat er naar verhouding af.",
			stored_cost_out_title: "Een schatting: de prijs per geladen kWh gedeeld door het rendement (laden + leveren) waarmee de planner rekent ({rt} %). Daarmee zit het verlies bij laden én bij leveren erin, zodat je hem kunt vergelijken met nu uit het net kopen. Het werkelijke rendement hangt af van het vermogen, de temperatuur en de SOC.",
			usable_k: "Bruikbaar",
			stored_cost_k: "Kostprijs",
			stored_cost_out_k: "Uit de accu",
			stored_cost_out_v: "ca. {out} ct/kWh",
			rte_set_v: "set {value}",
			rte_week_k: "Weekrendement",
			stored_cost_avg_v: "geladen {ct} ct/kWh"
		},
		next: {
			title: "Volgende stap",
			in: "over {time}",
			now: "nu",
			hours: "{h} u {m} min",
			minutes: "{m} min",
			at: "{time} · {action}",
			tomorrow: "morgen {time} · {action}",
			charge: "{kwh} uit het net, gemiddeld {price}.",
			deliver: "{kwh} uit de accu; stroom kost dan gemiddeld {price}.",
			export: "{kwh} terugleveren voor gemiddeld {price}.",
			hold: "De accu houdt de lading vast; stroom kost dan gemiddeld {price}.",
			hold_export: "De accu houdt de lading vast en de zon gaat naar het net: terugleveren levert nu meer op dan opslaan; stroom kost dan gemiddeld {price}.",
			indicative: "Indicatief: de prijzen van morgen zijn nog niet bekend.",
			none: "Geen wissel meer in het plan.",
			no_price_source: "Kies een prijsbron bij Instellingen → Bronnen om een plan te maken.",
			no_prices: "Geen prijzen sinds {time}; ZEPHYR houdt het net op nul.",
			price_now: "Stroom kost nu {price}",
			on_day: "{day} {time} · {action}"
		},
		status: {
			loading: "ZEPHYR wordt geladen…",
			not_loaded: "ZEPHYR is niet geladen. Controleer de integratie onder Instellingen → Apparaten en diensten.",
			disconnected: "Geen verbinding met Home Assistant. De waarden hieronder zijn van {time}.",
			reloading: "ZEPHYR start opnieuw…",
			coming: "Dit scherm komt in een volgende versie van het paneel.",
			panel_stale: "Het paneel in deze browser is niet het paneel van ZEPHYR {version} (build {panel}, verwacht {disk}). Herstart Home Assistant en herlaad de pagina (Ctrl+F5); helpt dat niet, download ZEPHYR opnieuw in de Marketplace.",
			reload: "Herladen"
		},
		plan: {
			title: "Prijzen en plan",
			title_today: "vandaag",
			title_tomorrow: "morgen",
			title_both: "vandaag en morgen",
			period: "Periode",
			today: "Vandaag",
			tomorrow: "Morgen",
			both: "48 uur",
			now: "Nu · {time}",
			per_kwh: "per kWh, all-in",
			unknown: "nog niet bekend",
			expected_at: "meestal rond 13:00",
			known_at: "bekend sinds {time}",
			sun_day: "zon verwacht {kwh}",
			sun_today: "zon vandaag {kwh}",
			sun_rest: "nog {kwh}",
			stats: "gem. {avg} · laagst {low} · hoogst {high}",
			no_prices: "Geen prijzen voor nu. ZEPHYR houdt het net op nul tot er weer prijzen zijn.",
			reserve: "Opgeslagen prijzen: de prijsbron heeft nog geen prijs voor nu.",
			indicative: "De prijzen van morgen zijn nog niet bekend. Het plan voor morgen is indicatief (patroon van vandaag, gestreept).",
			indicative_forecast: "De prijzen van morgen zijn nog niet bekend. Het plan voor morgen rekent met de verwachting van {name} (gestreept).",
			no_quarters: "Geen prijzen voor deze periode.",
			now_short: "nu",
			indicative_short: "indicatief",
			tip_buy: "Inkoop {price}",
			tip_sell: "Teruglevering {price}",
			tip_soc: "SOC na dit kwartier {soc}",
			tip_energy: "Zon {solar} · huis {load}",
			aria: "Prijzen per kwartier; laagst {low} om {low_time}, hoogst {high} om {high_time}. Pijltjestoetsen tonen een kwartier.",
			legend_price: "Prijs per kwartier",
			legend_soc: "SOC verwacht",
			mode_note: "ZEPHYR volgt dit plan nu niet, want de modus {mode} is gekozen.",
			shadow_note: "De schaduwmodus staat aan. Je ziet hier wat ZEPHYR zou doen, maar de accu wordt niet aangestuurd.",
			tip_empty: "Accu op minimum: leveren zodra er weer lading is",
			legend_empty: "Accu op minimum",
			legend_soc_past: "SOC gemeten",
			actual: "werkelijk",
			no_record: "Niet vastgelegd (HA stond uit)",
			tip_soc_past: "SOC na dit kwartier {soc} (gemeten)",
			tip_energy_past: "Zon {solar} · huis {load}",
			legend_solar: "Zon",
			tip_skip_start_cost: "Niet geladen: een losse laadstart loont niet",
			tip_airco: "Niet uit de accu {kwh}",
			legend_solar_over: "Zon over (accu kan laden)",
			spread: "prijsverschil {value}",
			spread_title: "Hoeveel hoger de prijs in het duurste kwartier is dan het daggemiddelde. Ruwe maat voor wat leveren op de duurste momenten oplevert, vóór verlies (± 14 %) en slijtage. Bij een gemiddelde rond nul of negatief: het verschil in euro.",
			tip_appliances: "Apparaten: {kwh}",
			runs_label: "Geplande apparaten",
			curtail_mark: "Zonne-overschot wordt afgeknepen",
			tip_curtail: "Terugleverprijs {price}: zonne-overschot {kwh} wordt afgeknepen",
			tip_export_cost: "Teruglevering kost {euro} (geen afknijpen ingesteld)",
			neg_today: "Vandaag {hours} uur negatieve terugleverprijs. Afknijpen staat uit; dat kost naar verwachting {euro}.",
			neg_tomorrow: "Morgen {hours} uur negatieve terugleverprijs. Afknijpen staat uit; dat kost naar verwachting {euro}.",
			neg_both: "Vandaag en morgen {hours} uur negatieve terugleverprijs. Afknijpen staat uit; dat kost naar verwachting {euro}.",
			neg_link: "Instelling aanpassen →",
			legend_negative: "Negatieve terugleverprijs",
			fc_would: "zou nu {action}",
			fc_used: "plan rekent mee",
			fc_source: "bron: {name}",
			fc_action_L: "laden",
			fc_action_H: "vasthouden",
			fc_action_H0: "vasthouden, zon naar het net",
			fc_action_N: "leveren",
			fc_action_X: "terugleveren",
			fc_label: "Verwacht",
			fc_stats: "gem. {avg} · laagst {lowat} · hoogst {at}",
			fc_info: "alleen ter info",
			legend_price_bands: "Prijs: laag · normaal · hoog",
			fc_info_label: "Wat de verwachting in de grafiek betekent",
			fc_info_bar_low: "Staaf: de prijs waarmee de planner rekent, de lage kant van de verwachting.",
			fc_info_bar_mid: "Staaf: de prijs waarmee de planner rekent, de middelste verwachting.",
			fc_info_line: "Stippellijn: de middelste verwachting.",
			fc_info_band: "Vlak: de band van laag tot hoog. Ongeveer 8 van de 10 prijzen vallen erbinnen.",
			fc_info_careful: "De planner rekent voorzichtig met de lage kant van de verwachting.",
			fc_old: "Verwachting van {when}: {h} uur oud bij het eerste verwachte kwartier.",
			fc_anchor: "Bijgesteld met {d} op de laatste echte prijzen, aflopend over 24 uur.",
			force: "Laden forceren",
			force_title: "Accu vol laden?",
			force_more: "Laadt de accu vol op de goedkoopste kwartieren van de bekende prijzen, ook als het niet loont. Gaat vanzelf uit als de accu vol is.",
			force_on: "Laden geforceerd sinds {time} – tot vol.",
			force_stop: "Stoppen",
			force_link: "Toch vol laden",
			force_now: "Laden geforceerd – laadt nu tot vol.",
			force_at: "Laden geforceerd – laadt vanaf {time} tot vol.",
			force_at_tomorrow: "Laden geforceerd – laadt morgen vanaf {time} tot vol.",
			force_full: "Laden geforceerd – de accu is al vol.",
			force_none: "Laden geforceerd, maar het plan heeft geen laadkwartier binnen de bekende prijzen.",
			force_since: "Aan sinds {time}",
			spread2: "prijsverschil {diff}",
			spread2_from: "laden en leveren loont vanaf {be}",
			spread2_how: "Gemiddelde van de {n} duurste min de {n} goedkoopste kwartieren ({kwh}, wat de accu kan laden): {high} − {low} = {diff}.",
			spread2_pays: "Laden uit het net loont pas boven ±{be}, door verlies, slijtage en de kosten van laden.",
			spread2_market: "Op de kale marktprijs: {pct} %.",
			spread2_later: "Het plan kan de lading ook vasthouden voor een duurdere dag.",
			spread2_gain: "Volle accu ({kwh}) laden en leveren: ±\xA0{eur} winst",
			spread2_loss: "Volle accu ({kwh}) laden en leveren: ±\xA0{eur} verlies",
			markup_missing: "De opslag op de inkoop ontbreekt ({supplier} publiceert die niet): de prijzen hieronder zijn ±1–3 ct te laag.",
			markup_missing_link: "Invullen",
			tip_breaker: "Laden max. {kw} (automaat gedeeld met {names})",
			tip_breaker_plain: "Laden max. {kw} (automaat gedeeld)",
			fc_band_low: "De planner rekent met de onderkant van de band, {x}× verbreed omdat de verwachting er vaak naast zat.",
			fc_band_link: "Waarde uit de band",
			all: "Alles",
			title_all: "alle dagen",
			tip_sell_bonus: "Teruglevering {price} (+{pct} % zonnebonus)",
			legend_bonus: "Zonnebonus op teruglevering",
			estimate_pattern: "{date} is een schatting: het patroon van de dag ervoor. Het plan rekent ermee met een marge; totalen en besparing tellen hem niet mee.",
			estimate_forecast: "{date} is een schatting uit de verwachting van {name}. Het plan rekent ermee met een marge; totalen en besparing tellen hem niet mee.",
			forecast_only: "Vanaf {date}: alleen de verwachting van {name} (gestreept, met de band). Het plan rekent er nog niet mee; de prijzen komen morgen rond 13:00.",
			day_after: "Overmorgen",
			day_after_source: "verwachting van {name}, nog niet bekend",
			all72: "72 uur",
			title_all72: "vandaag t/m overmorgen",
			forecast_both: "De prijzen van morgen zijn nog niet bekend: het plan rekent morgen met de verwachting van {name} (gestreept). Vanaf {date} staat alleen de verwachting erbij; daar rekent het plan nog niet mee. De prijzen komen rond 13:00.",
			plan_card_title: "Inplannen",
			plan_card_sub: "Tik op een apparaat om een programma te plannen. Bij de laadpaal leg je een reservering vast.",
			flex_label: "Laadreserveringen",
			flex_title: "Laadreserveringen",
			flex_line: "{name} · {from}–{to} · {kw} kW · {kwh} · ± {cost}",
			flex_line_via: "{name} · {from}–{to} · {kw} kW · {kwh} · ± {cost} · via {via}",
			flex_battery_waits: "de accu laadt niet in dit blok",
			flex_battery_limit: "de accu laadt max. {w} in dit blok",
			flex_battery_limit_per_set: "de accu laadt max. {w} per set in dit blok",
			tip_flex: "Laadreservering {name}: {kw} kW (via {via})",
			tip_flex_hold: "Laadreservering {name}: {kw} kW (via {via}); de accu laadt niet",
			tip_flex_limit: "Laadreservering {name}: {kw} kW (via {via}); de accu laadt max. {w}",
			tip_flex_limit_per_set: "Laadreservering {name}: {kw} kW (via {via}); de accu laadt max. {w} per set",
			legend_flex: "Laadreservering",
			own_title: "Door ZEPHYR gepland",
			own_line_parts: "{name} · {from}–{to} in {n} delen · {kw} kW · {kwh} · ± {cost}",
			tip_own: "{name}: {kw} kW, door ZEPHYR gepland",
			legend_own: "Door ZEPHYR gepland",
			legend_sell: "Terugleverprijs",
			sell_split: "In de staaf",
			sell_line: "Als lijn",
			sell_off: "Uit",
			legend_sell_part: "Teruglevering (vaag onderste deel; erboven het verschil)",
			tip_spread: "Verschil {price}"
		},
		blocks: {
			title: "Blokken",
			none: "Geen blokken in het plan.",
			tomorrow: "morgen",
			charge: "{kwh} · gem. {price}",
			deliver: "{kwh} · stroom gem. {price}",
			hold: "stroom gem. {price}",
			hold_export: "zon naar het net · stroom gem. {price}",
			export: "{kwh} · gem. {price}",
			what_charge: "Laden uit het net",
			what_deliver: "Leveren aan het huis",
			what_hold: "Vasthouden",
			what_export: "Overschot terugleveren",
			indicative: "indicatief",
			title_today: "Blokken vandaag",
			title_tomorrow: "Blokken morgen",
			title_both: "Blokken, 48 uur",
			none_tomorrow: "Nog geen blokken voor morgen.",
			solar: "laadt ± {kwh} met zon",
			what_hold_export: "Vasthouden",
			title_all: "Blokken, alle dagen",
			what_sun: "Zon dekt het huis",
			sun_export: "overschot naar het net · teruglevering gem. {price}",
			sun_hold: "de accu hoeft niets te leveren",
			day_today: "Vandaag",
			day_tomorrow: "Morgen",
			day_yesterday: "Gisteren",
			until: "tot {when}"
		},
		why: {
			title: "Waarom dit plan",
			cheapest: "Goedkoopst laden: {time} (gemiddeld {price}).",
			peak: "Duurste moment: {time} ({price}). Daar levert de accu het meeste op.",
			no_charge: "Laden uit het net is in deze periode niet goedkoper dan wachten; de accu gebruikt wat er is.",
			indicative: "Morgen is nog indicatief; de prijzen komen meestal rond 13:00 en dan rekent het plan opnieuw.",
			title_today: "Waarom dit plan, vandaag",
			title_tomorrow: "Waarom dit plan, morgen",
			title_both: "Waarom dit plan",
			solar: "Zon laadt de accu {day}tussen {from} en {to} (± {kwh}).",
			b: {
				cost: "Een kWh kost in de accu dan {cost} (verlies en slijtage meegerekend).",
				later: "Later vervangt die kWh stroom van gemiddeld {later}.",
				later_gain: "Later vervangt die kWh stroom van gemiddeld {later}: scheelt ± {gain}.",
				limit_full: "Om {time} is de accu vol ({soc}).",
				limit_enough: "Tot {soc}: meer laden levert later niets extra op.",
				earlier_dearer: "Eerder laden is duurder: vóór {time} {price}.",
				charge_solar: "Zonne-overschot gaat de accu in.",
				hold_for_later: "De acculading is straks meer waard: vanaf {from} gemiddeld {later}.",
				hold_for_later_peak: "De acculading is straks meer waard: vanaf {from} gemiddeld {later}, piek {peak} om {at}.",
				hold_wait_cheaper: "De accu is leeg; laden wacht op {time}, dan {price}.",
				hold_empty: "De accu is leeg en laden uit het net loont nu niet.",
				buffer: "De planner houdt {buffer} achter als buffer voor onverwacht verbruik (instelling Buffer). Valt het verbruik hoger uit, dan levert de accu door tot {min}.",
				hold_full: "De accu is vol; leveren loont nu niet.",
				hold_no_gain: "Leveren levert nu niet meer op dan vasthouden: de prijs wordt later niet hoger.",
				hold_calibration: "Kalibratie: de accu blijft vol tot de set klaar is.",
				hold_export: "Zon gaat naar het net voor {price} per kWh; de accu houdt zijn lading vast.",
				deliver: "Als de accu levert, kost stroom {later}: meer dan de {cost} die de lading kostte.",
				deliver_start: "De stroom kost dan gemiddeld {later}; de accu levert wat er al in zat.",
				export: "Terugleveren levert {price} per kWh, meer dan bijladen later kost ({later}).",
				export_plain: "Terugleveren levert {price} per kWh.",
				empty_from: "Vanaf {time} leeg",
				avg: "gem. {price}",
				no_grid_charge_title: "Geen laden uit het net",
				no_grid_charge: "Laden uit het net loont niet: het verschil tussen de lage en de hoge prijzen is te klein voor het verlies bij laden en leveren en de kosten.",
				saving_today: "Verwacht voor de rest van vandaag: {cost} stroomkosten, zonder accu {without} · besparing ± {saving}",
				saving_day: "Verwacht {day}: {cost} stroomkosten, zonder accu {without} · besparing ± {saving}",
				buffer_used_title: "Buffer gebruikt vanaf {time}",
				buffer_used: "De accu levert {kwh} uit de buffer ({buffer}): om {time} laadt hij goedkoper bij.",
				buffer_used_no_refill: "De accu levert {kwh} uit de buffer ({buffer}): later laadt hij goedkoper bij.",
				limit_solar: "Niet verder: overdag vult de zon de accu (± {kwh}).",
				sun_today: "Zon vandaag ± {kwh}",
				sun_day: "Zon {day} ± {kwh}",
				sun_to_battery: "{kwh} de accu in",
				sun_to_house: "{kwh} direct naar het huis",
				sun_to_grid: "{kwh} naar het net",
				sun_no_battery: "{parts}; niets over voor de accu.",
				room_solar: "Ruimte maken voor de zon: vanaf {time} zou de accu vol zijn en past {kwh} zon niet meer (die gaat dan naar het net voor {price}).",
				room_export_solar: "Nu terugleveren levert {now} op, later zou dezelfde zon {then} opbrengen.",
				room_gain: "Scheelt ± {gain}.",
				room_negative: "Ruimte maken voor negatieve prijzen: {from}–{to} krijg je geld voor laden (laagste {price}), en dan is er {kwh} ruimte nodig.",
				room_negative_short: "Ruimte maken voor negatieve prijzen ({from}–{to}, laagste {price}).",
				skip_start_cost: "{from}–{to} (gem. {price}) niet apart laden: een losse laadstart kost {cost} en levert ± {gain} op. Laadt in het blok {block_from}–{block_to}.",
				room_foot_solar: "Het plan maakt vóór {time} {kwh} ruimte voor de zon.",
				room_foot_negative: "Het plan maakt vóór {time} {kwh} ruimte voor negatieve prijzen.",
				no_grid_charge_small: "Laden uit het net levert hooguit {eur} op; dat laat het plan liggen.",
				no_grid_charge_pair: "Beste paar: laden om {t1} à {p1}, gebruiken om {t2} à {p2}.",
				no_grid_charge_full: "Laden uit het net is niet nodig: de accu is (bijna) vol.",
				no_grid_charge_covered: "Laden uit het net is niet nodig: wat nu in de accu zit, dekt de dure kwartieren al.",
				deliver_small: "De accu gebruikt hier zijn laatste lading ({later}); de winst is klein.",
				deliver_empty: "Leeg vanaf {time}; daarna draait het huis op het net.",
				hold_for_forecast: "Vasthouden voor {day}: verwacht {forecast} (± {margin}), {when} kan {known}.",
				paused_for_excluded: "Verwacht {kwh} verbruik dat niet uit de accu mag ({from}–{to}); daarom laadt de accu dan niet uit het net.",
				no_export_bonus: "Niet terugleveren uit de accu: binnen het tijdvak van de zonnebonus ({from}–{to}) mag dat niet volgens de voorwaarden van {supplier}.",
				no_export_bonus_plain: "Niet terugleveren uit de accu: binnen het tijdvak van de zonnebonus ({from}–{to}) mag dat niet volgens de voorwaarden van je leverancier.",
				house_temperature_more_tomorrow: "Morgen kouder: ±{kwh} meer verbruik verwacht.",
				house_temperature_less_tomorrow: "Morgen zachter: ±{kwh} minder verbruik verwacht.",
				house_temperature_more_today: "Vandaag kouder: ±{kwh} meer verbruik verwacht.",
				house_temperature_less_today: "Vandaag zachter: ±{kwh} minder verbruik verwacht.",
				boiler_short: "{name}: vóór {until} past maar {planned} van de {need} die nog nodig is. Er zijn te weinig goedkope uren over of te weinig ruimte op de aansluiting.",
				export_best: "Terugleveren om {at} loont het meest: {sell} (met +{pct} % zonnebonus), hoger dan om {compare_at} ({compare_sell}).",
				export_best_only: "Terugleveren om {at}: {sell}, met +{pct} % zonnebonus.",
				sun_export: "De zon dekt het huis; de accu hoeft niets te leveren. Het overschot gaat naar het net voor {price} per kWh.",
				sun_hold: "De zon dekt het huis; de accu hoeft niets te leveren.",
				tiny_demand: "Het huis vraagt nu heel weinig (±{w} W); leveren levert bijna niets op.",
				moved_for_flex: "Accu laden verschoven van {from} naar {to} voor de laadreservering van {name} (via {via}).",
				moved_for_flex_plain: "Accu laden verschoven van {from} naar {to} voor de laadreservering van {name}.",
				hold_for_flex: "{from}–{to}: de accu laadt niet uit het net tijdens de laadreservering van {name} (via {via}).",
				hold_for_flex_plain: "{from}–{to}: de accu laadt niet uit het net tijdens de laadreservering van {name}.",
				moved_for_flex_none: "De accu laadt niet om {from}, vanwege de laadreservering van {name} (via {via}).",
				moved_for_flex_none_plain: "De accu laadt niet om {from}, vanwege de laadreservering van {name}.",
				hold_for_flex_hold: "{from}–{to}: de accu laadt en levert niet tijdens de laadreservering van {name} (via {via}).",
				hold_for_flex_hold_plain: "{from}–{to}: de accu laadt en levert niet tijdens de laadreservering van {name}."
			},
			title_all: "Waarom dit plan"
		},
		sets: /* @__PURE__ */ JSON.parse("{\"none\":\"Nog geen set gevonden.\",\"summary\":\"Samenvatting\",\"batteries\":\"Accu's\",\"all_online\":\"{n} · alle online\",\"some_offline\":\"{n} · niet alle online\",\"soc_spread\":\"SOC-spreiding\",\"cell_spread_today\":\"Celspreiding vandaag\",\"set\":\"Set {n}\",\"packs_n\":\"{n} accu's\",\"power\":\"Vermogen\",\"solar\":\"Zon\",\"inverter\":\"Omvormer\",\"last_full\":\"Laatst 100 %\",\"today\":\"vandaag\",\"unknown\":\"onbekend\",\"switches\":\"Schakelingen\",\"switches_n\":\"{n} in 24 u\",\"switches_tip\":\"waarvan door ZEPHYR gevraagd: {n}\",\"limits\":\"Grenzen in de set\",\"add\":\"+ Set toevoegen\",\"max_sets\":\"Maximaal 6 sets\",\"in_set\":\"Accu's in de set\",\"pack_power_note\":\"Vermogen aan de accukant · − = leveren\",\"built_in\":\"Ingebouwd\",\"pack\":\"Accu {n}\",\"unknown_type\":\"type onbekend\",\"temp\":\"Temperatuur\",\"cells\":\"Cellen\",\"cell_delta\":\"Celverschil\",\"cell\":{\"good\":\"Goed\",\"balancing\":\"Balanceert\",\"imbalance\":\"Onbalans\",\"null\":\"–\"},\"cell_note\":\"Celverschil = hoogste min laagste celspanning in de accu (de set meldt per 10 mV). In het midden van de lading zegt het weinig: de spanning van LiFePO4 is daar vlak. Het wordt beoordeeld als de accu (bijna) vol is en met weinig stroom laadt (hooguit 0,1 C): tot 30 mV Goed, tot 100 mV Balanceert (normaal bovenin; de set werkt het weg), daarboven Onbalans.\",\"activity_title\":\"Activiteit · afgelopen 24 uur\",\"no_activity\":\"Nog geen kwartieren in het kostenlogboek.\",\"status\":{\"offline\":\"Offline\",\"fault\":\"Storing\",\"calibrating\":\"Kalibreert\",\"bypass\":\"Bypass\",\"standby\":\"Stand-by\",\"charging\":\"Laden\",\"discharging\":\"Leveren\",\"full\":\"Vol\",\"empty\":\"Leeg\",\"unused\":\"Uit\"},\"not_judged\":\"bij vol beoordeeld\",\"not_judged_title\":\"Het celverschil wordt beoordeeld als de accu (bijna) vol is en met weinig stroom laadt.\",\"days_title\":\"Accutotalen · afgelopen 7 dagen\",\"days_solar\":\"laden uit zon\",\"days_grid\":\"laden uit net\",\"days_house\":\"leveren aan huis\",\"days_export\":\"leveren aan net\",\"days_note\":\"kWh aan de accukant van de omvormer (AC) · vandaag tot nu\",\"days_up\":\"geladen ↑\",\"days_down\":\"geleverd ↓\",\"days_charged\":\"Geladen\",\"days_charged_sub\":\"zon + net\",\"days_delivered\":\"Geleverd\",\"days_delivered_sub\":\"huis + net\",\"days_cycles\":\"Cycli\",\"days_soc\":\"SOC\",\"days_soc_sub\":\"laagste – hoogste\",\"days_week\":\"Week\",\"days_week_charged\":\"geladen {kwh} kWh (zon {solar} · net {grid})\",\"days_week_delivered\":\"geleverd {kwh} kWh\",\"days_week_cycles\":\"{n} cycli\",\"days_week_efficiency\":\"rendement {pct}\",\"days_week_price\":\"uit net gem. {price}/kWh\",\"days_explain\":\"Cycli = geleverd ÷ bruikbare capaciteit ({usable} kWh tussen de grenzen). Rendement = geleverd ÷ geladen over de week, met de verandering in SOC verrekend. Uit het kostenlogboek, per afgesloten kwartier.\",\"days_n\":\"{n} dagen\",\"edit_aria\":\"{name} bewerken\",\"phase_unknown\":\"fase ?\",\"phases\":\"Fasen\",\"phase_unknown_note\":\"Fase onbekend: ZEPHYR rekent dan met het slechtste geval.\",\"edit_title\":\"{name} bewerken\",\"close\":\"Sluiten\",\"name\":\"Naam\",\"phase\":\"Fase\",\"phase_dont_know\":\"Weet ik niet\",\"recognise\":\"Herkennen\",\"model\":\"Model\",\"serial\":\"Serienummer\",\"copy\":\"kopiëren\",\"copied\":\"gekopieerd\",\"ip\":\"IP-adres\",\"power_now\":\"Vermogen nu\",\"live\":\"live\",\"recognise_help\":\"Het serienummer staat op het typeplaatje van de omvormer en in de Zendure-app. Herkennen: zet een apparaat aan en kijk welke set het vermogen ziet veranderen. De fase is nodig om bij laden uit het net de hoofdzekering te bewaken.\",\"cancel\":\"Annuleren\",\"save\":\"Opslaan\",\"packs_1\":\"1 accu\",\"max_charge\":\"Laden max. {w}\",\"max_deliver\":\"Leveren max. {w}\",\"model_max\":\"(model: {w})\",\"limits_more\":\"Meer over het maximale vermogen\",\"limits_lower\":\"De set meldt zelf {w}. Dat is waarschijnlijk ingesteld in de Zendure-app of door een ander systeem. ZEPHYR houdt zich aan wat de set meldt.\",\"blocked_charge\":\"Laden geblokkeerd (0 W): de set meldt max. laden 0 W.\",\"blocked_deliver\":\"Leveren geblokkeerd (0 W): de set meldt max. leveren 0 W.\",\"limit_changed_charge\":\"laden gewijzigd om {time} (was {w})\",\"limit_changed_deliver\":\"leveren gewijzigd om {time} (was {w})\",\"together\":\"Samen\",\"asked\":\"gevraagd {w}\",\"asked_label\":\"Gevraagd\",\"dist_active\":\"actief\",\"dist_rest\":\"rust\",\"dist_blocked\":\"Start mislukt, even overgeslagen ({min} min).\",\"start_time\":\"Starttijd\",\"start_time_v\":\"koud {cold} s, wakker {awake} s\",\"og\":{\"title\":\"Off-grid-stopcontact\",\"on\":\"Aan\",\"off\":\"Uit\",\"eco\":\"Economisch\",\"power_now\":\"{w} nu\",\"off_now\":\"Staat uit\",\"waiting\":\"Wacht op de set…\",\"failed\":\"De set nam het niet over en staat nog {state}. Probeer het opnieuw of kijk in de Zendure-app.\",\"shadow\":\"Schaduwmodus: ZEPHYR zet het stopcontact niet om.\",\"awake\":\"Levert stroom: de set gaat niet in stand-by.\"},\"sf\":{\"now_deliver\":\"Levert {w} kW van {limit} kW, sinds {since}\",\"now_charge\":\"Laadt {w} kW van {limit} kW, sinds {since}\",\"cause_heat\":\"Waarschijnlijk te warm: {temps}.\",\"cause_low_soc\":\"Accu bijna leeg; de set beperkt zelf.\",\"cause_unknown\":\"De set geeft geen reden.\",\"inv\":\"omvormer {c} °C\",\"pack\":\"accu {c} °C\",\"holds\":\"ZEPHYR vraagt niet meer dan de set haalt.\",\"past_1\":\"Afgelopen 24 u één keer minder dan gevraagd:\",\"past_n\":\"Afgelopen 24 u {n} keer minder dan gevraagd, laatst:\",\"last\":\"{from}–{until}, gem. {mean} van {limit} kW ({cause}).\",\"short_heat\":\"warmte\",\"short_low_soc\":\"bijna leeg\",\"short_unknown\":\"reden onbekend\",\"holds_heat\":\"ZEPHYR vraagt niet meer dan de set haalt en gaat weer omhoog als hij afkoelt.\",\"cause_stuck\":\"De set lijkt vast te zitten: het vermogen beweegt niet mee met de opdracht. Herstart de set: zet hem uit met de knop (6 s ingedrukt houden), wacht 3 minuten en zet hem weer aan.\",\"short_stuck\":\"lijkt vast\",\"cause_pack_low\":\"Beperkt: één accu is bijna leeg of vol ({min}–{max} %); de set past zich aan die accu aan. Herstarten helpt niet.\",\"cause_pack_imbalance\":\"Beperkt: de accu's lopen uiteen ({min}–{max} %); de set balanceert ze. Herstarten helpt niet.\",\"short_pack_low\":\"één accu bijna leeg of vol\",\"short_pack_imbalance\":\"accu's balanceren\",\"cause_near_full\":\"Accu bijna vol: de set remt het laden zelf af. Herstarten helpt niet.\",\"short_near_full\":\"bijna vol\",\"cause_set_limit\":\"De set laadt niet sneller dan dit, waarschijnlijk door het aantal accu's. ZEPHYR leert dit en plant ermee. Herstarten helpt niet.\",\"short_set_limit\":\"eigen maximum van de set\"},\"cycles_before\":\"Cycli vóór ZEPHYR\",\"cycles_before_help\":\"ZEPHYR telt vanaf de installatie. Vul hier in wat de set al had (bijv. uit de Zendure-app), als je het totaal wilt zien. Een andere integratie kan cycli anders tellen; kleine verschillen zijn normaal. Leeg = 0.\",\"cycles_before_bad\":\"Vul een getal in tussen 0 en 100.000.\",\"cal_short\":\"Kalibreert · leveren wacht tot uiterlijk {until}\",\"cal_latest\":\"leveren uiterlijk weer om {until}\",\"cal_what\":\"De set stelt zijn SOC bij en levert intussen niet; laden mag wel. Daarna levert ZEPHYR weer volgens het plan.\",\"calibrating_packs\":\"Tijdens het kalibreren kan een accu stilstaan of een andere SOC tonen; dat hoort erbij.\",\"cal_stat\":\"Kalibratie\",\"cal_stat_v\":\"bezig · tot uiterlijk {until}\",\"calibrating_since\":\"Kalibreert sinds {since}\",\"calibrating_note\":\"De set stelt zijn SOC bij. Leveren wacht tot hij klaar is, uiterlijk tot {until}; laden mag wel.\",\"pack_idle\":\"Doet niet mee\",\"pack_idle_deliver\":\"De set levert, maar deze accu staat in rust (0 W). Blijft dat zo terwijl de set minder levert dan gevraagd, herstart de set dan.\",\"pack_idle_charge\":\"De set laadt, maar deze accu staat in rust (0 W).\",\"pref_first\":\"eerst\",\"pref_after\":\"daarna\",\"pref_title\":\"Voorkeursset: levert en laadt eerst als één set genoeg is\",\"rank\":\"Volgorde\",\"rank_v\":\"leveren {deliver} · laden {charge}\",\"group\":\"Groep\",\"group_by_phase\":\"Per fase\",\"group_hint_phase\":\"Zitten sets op dezelfde fase op een andere groep in de meterkast? Geef sets op dezelfde groep dezelfde letter, en sets op een andere groep een andere letter. Zitten ze allemaal op dezelfde groep, laat dan Per fase staan: sets op dezelfde fase delen een groep van 16 A.\",\"group_hint_own\":\"Sets met letter {group} zitten samen op één groep; hun zekering vul je in bij Instellingen (leeg: 16 A). Sets op dezelfde fase op een andere groep krijgen een andere letter.\",\"fuse_phase\":\"op {phase}\",\"fuse_group\":\"groep {group}\",\"fuse_unknown\":\"sets zonder fase\",\"fuse_all\":\"alle sets samen\",\"fuse_capped\":\"{sets}: samen max. {w}, groep van {a} A {where}.\",\"fuse_capped_default\":\"{sets}: samen max. {w}, groep van {a} A {where} (standaard; aan te passen per set of bij Instellingen).\",\"switches_today_n\":\"{n} vandaag\",\"switches_today_tip\":\"gaan laden: {charge} · gaan leveren: {deliver} · waarvan door ZEPHYR gevraagd: {own}\",\"days_week_efficiency_meter\":\"rendement {meter} (meter) · {set} (set)\",\"eff_title\":\"Rendement per set\",\"eff_note\":\"Deze week. Meter: aan het stopcontact, inclusief stand-by. Set: wat de set zelf meldt, over de dagen dat zijn vermogenssensor meetelde.\",\"eff_standby\":\"stand-by {w} W\",\"eff_together\":\"Samen\",\"read_only_elsewhere\":\"Ook in Zendure-HA (alleen lezen). Verander daar geen instellingen van de set. Staat Operation niet meer op Off, dan gaat ZEPHYR terug naar de schaduwmodus.\",\"ceiling\":\"Laadt tot ±{w}\",\"ceiling_learned\":\"(geleerd)\",\"ceiling_limit\":\"(geleerd; grens {limit})\",\"ceiling_title\":\"Deze set laadde {n} keer op {days} dagen niet sneller dan ±{w}, ook koel en ruim onder vol. Waarschijnlijk door het aantal accu's. ZEPHYR plant ermee.\",\"breaker_limiting\":\"Automaat gedeeld met {names} ({w}): sets laden hooguit {room} per fase.\",\"breaker_calm\":\"Automaat gedeeld met {names} ({w}).\",\"breaker_stale\":\"Meter {name} geeft geen waarde: ZEPHYR rekent met 0 W.\",\"breaker_sensors\":\"andere verbruikers op de groep\",\"own\":{\"title\":\"Gebruik en grenzen\",\"use\":\"Set gebruiken\",\"use_on\":\"ZEPHYR stuurt deze set en rekent hem mee.\",\"use_off\":\"Uit: ZEPHYR stuurt deze set niet en rekent hem niet mee, bijvoorbeeld als je hem in de winter uitzet. Wat de set geleerd heeft, blijft staan.\",\"min_soc\":\"Eigen minimum\",\"max_soc\":\"Eigen maximum\",\"max_charge\":\"Laden max.\",\"max_deliver\":\"Leveren max.\",\"capacity_kwh\":\"Capaciteit\",\"general\":\"algemeen {v} %\",\"as_set\":\"zoals de set\",\"auto\":\"automatisch {v}\",\"soc_help\":\"Strenger dan de algemene grens; wordt naar deze set geschreven als ZEPHYR live stuurt.\",\"firmware_range\":\"De set zelf kent alleen 0–50 % en 70–100 %; ZEPHYR houdt deze grens zelf aan.\",\"err_range_min\":\"Tussen 5 en 90 %.\",\"err_above_general\":\"Hoger dan het algemene minimum ({min} %), of leeg.\",\"err_range_max\":\"Tussen 50 en 100 %.\",\"err_below_general\":\"Lager dan het algemene maximum ({max} %), of leeg.\",\"err_gap\":\"Minstens 10 procentpunt boven het minimum.\",\"err_range_w\":\"Tussen 0 en 10.000 W, of leeg.\",\"err_range_kwh\":\"Tussen 0,1 en 100 kWh, of leeg.\"},\"one_off\":\"{n} · 1 set uit\",\"some_off\":\"{n} · {off} sets uit\",\"acpv\":{\"title\":\"Omvormer op de PV-IN AC-poort\",\"auto_found\":\"Automatisch (gevonden)\",\"auto_none\":\"Automatisch (niet gezien)\",\"yes\":\"Ja\",\"no\":\"Nee\",\"help\":\"Alleen met een omvormer op die poort meldt ZEPHYR als de poort dicht staat. Panelen op de MPPT-ingangen tellen hier niet.\"},\"planner_eta_set_days\":\", gemeten over de laatste {n} dagen\",\"planner_eta_set_day\":\", gemeten over de laatste dag\",\"planner_eta_meter\":\", uit de meter van de set\",\"planner_eta_meter_days\":\", uit de meter van de set ({n} dagen)\",\"planner_eta_soc\":\", SOC-correctie over {n} dagen\",\"planner_eta_soc_one\":\", SOC-correctie over 1 dag\",\"planner_eta_drain\":\"; eigen verbruik in rust {w} W apart\",\"planner_eta_title\":\"De planner rekent laden en leveren apart, per vermogen, over de laatste 14 dagen, en het eigen verbruik in rust apart. Het rendement van 7 dagen hierboven bevat dat eigen verbruik wel; daarom is het lager.\",\"days_cycles_n\":\"{n} cycli\",\"days_idle\":\"rust\",\"days_tile_charged\":\"zon {solar} · net {grid}\",\"days_tile_eff\":\"Rendement\",\"days_tile_eff_meter\":\"meter\",\"days_tile_price\":\"Laden uit net\",\"days_tile_price_sub\":\"gem. per kWh\",\"eff_power_off\":\"Geen rendement (set) en stand-by: de vermogenssensor van deze set staat uit.\",\"eff_power_open\":\"Sensor openen\",\"eff_power_wait\":\"Geen rendement (set) en stand-by: nog te weinig gegevens van de vermogenssensor.\",\"eff_power_missing\":\"Geen rendement (set) en stand-by: deze set heeft geen vermogenssensor.\",\"planner_eta_meter_window\":\", uit de meter: laatste {n} dagen ({kwh} kWh erin)\",\"planner_eta_window\":\"Venster van de meter: {from} t/m {to}.\",\"planner_eta_since\":\"Opnieuw begonnen op {since}, na een wijziging van de meter of de capaciteit.\",\"planner_eta_title_meter\":\"De planner rekent met het rendement uit de meter van de set, over de laatste dagen (hooguit 60), en het eigen verbruik in rust apart. Sets zonder meter tellen mee zoals gemeten aan de set of met de standaard. De SOC telt alleen aan het begin en eind van het venster, op een rustig uur.\",\"eff_title_planner\":\"Rendement\",\"planner_eta_label\":\"Planner (alle sets)\",\"planner_eta_value\":\"laden {in} %, leveren {out} % (heen en terug {rte} %)\",\"planner_eta_manual\":\", zelf ingevuld\",\"planner_eta_default\":\", standaard (nog te weinig gemeten)\",\"planner_eta_set_window\":\", gemeten aan de sets: laatste {n} dagen ({kwh} kWh erin)\",\"planner_eta_set_measured\":\", gemeten aan de sets\",\"planner_eta_mixed\":\"; niet alle sets op dezelfde manier\",\"planner_eta_window_all\":\"Venster: {from} t/m {to}.\",\"planner_eta_title_manual\":\"De planner rekent met het rendement dat je zelf invulde bij Planner → Rendement heen en terug, gelijk verdeeld over laden en leveren. Leegmaken: weer gemeten.\",\"planner_eta_title_set\":\"De planner rekent met het rendement gemeten aan de set zelf: wat hij laadde en leverde tegen wat zijn SOC deed, over de laatste dagen (hooguit 60). Zonder meter is dat de beste maat; wat de set per vermogen meldt, overschat het rendement.\",\"planner_eta_title_default\":\"Nog te weinig gemeten (minstens een week en twee keer de accu vol erdoor): de planner rekent voorzichtig met 85 % heen en terug. Je kunt zelf een rendement invullen bij Planner → Rendement heen en terug.\",\"eff_meter\":\"{meter} (meter)\",\"eff_no_meter_pre\":\"geen meter\",\"eff_set\":\"{set} (set)\",\"eff_set_n\":\"{set} (set, {n} sets)\",\"eff_set_few\":\"{set} (set, {n} van 7 dagen)\",\"eff_set_few_title\":\"Te weinig gegevens: de vermogenssensor van deze set telde maar {n} van de 7 dagen mee. Dit getal telt niet mee in Samen.\",\"eff_together_meter\":\"{meter} (meter, {n} sets)\",\"days_explain_meter\":\"Cycli = geleverd ÷ bruikbare capaciteit ({usable} kWh tussen de grenzen). Rendement: gemeten aan het stopcontact, met de meters van de sets.\",\"raise\":{\"line\":\"Laadgrens van de set: {w} (model: {model})\",\"short\":\"Verhogen\",\"button_one\":\"Laadgrens van {set} verhogen tot {w}\",\"button_many\":\"Laadgrens van de sets verhogen tot het maximum\",\"title\":\"Laadgrens van de set verhogen?\",\"confirm\":\"ZEPHYR zet de laadgrens in de set zelf op {w}. Die blijft daar staan, ook als je ZEPHYR niet meer gebruikt.\",\"confirm_many\":\"ZEPHYR zet de laadgrens in elke set zelf op het maximum van het model. Die blijft daar staan, ook als je ZEPHYR niet meer gebruikt.\",\"cancel\":\"Annuleren\",\"go\":\"Verhogen\",\"done\":\"Laadgrens verhoogd: {sets}. ZEPHYR gebruikt de nieuwe grens zodra de set hem meldt.\",\"failed\":\"Niet gelukt bij {set}: {why}\",\"shadow\":\"ZEPHYR schrijft niets in de schaduwmodus; de laadgrens van de set blijft zo.\"}}"),
		settings: /* @__PURE__ */ JSON.parse("{\"title\":\"Instellingen\",\"groups\":{\"general\":\"Algemeen\",\"battery\":\"Accu en grenzen\",\"sources\":\"Bronnen\",\"tariffs\":\"Tarieven\",\"planner\":\"Planner\",\"corrections\":\"Grote verbruikers\",\"testing\":\"Testfase\",\"vacation\":\"Vakantie\",\"house\":\"Apparaten\",\"about\":\"Over ZEPHYR\",\"consumers\":\"Verbruikers\",\"experimental\":\"Experimenteel\"},\"default\":\"standaard: {value}\",\"none\":\"leeg\",\"yes\":\"aan\",\"no\":\"uit\",\"more\":\"Meer uitleg over {label}\",\"readonly\":\"Alleen een beheerder kan instellingen wijzigen.\",\"reload_note\":\"Alle wijzigingen in deze groep worden samen opgeslagen. ZEPHYR start daarna kort opnieuw.\",\"supplier_note\":\"Met een leverancier gelden de bedragen uit de tarieventabel ({source}). Een leeg veld volgt de tabel; vul een eigen bedrag in om het te overschrijven.\",\"status\":{\"unset\":\"niet ingesteld\",\"missing\":\"niet gevonden: {entities}\",\"ok\":\"werkt\",\"interval\":\"meldt elke {s} s\",\"slots\":\"{n} prijzen in de sensor\",\"unavailable\":\"niet beschikbaar\",\"climate\":\"{mode} · {action}\",\"no_step\":\"nog geen meting\",\"steps\":\"elke {every} een stap van {kwh} kWh\",\"no_prices\":\"Deze sensor heeft geen prijzen voor vandaag/morgen; de planner kan niet plannen.\",\"supplier_all_in\":\"Dit is de all-in prijs van je leverancier. ZEPHYR heeft de kale marktprijs nodig (Nord Pool, ENTSO-E of EnergyZero) en rekent de prijs van je leverancier zelf uit. Kies een marktbron en bij Tarieven je leverancier.\",\"supplier_no_price\":\"Deze integratie van je leverancier heeft geen sensor met de stroomprijs van nu (in €/kWh). Kies een marktbron (Nord Pool, ENTSO-E of EnergyZero) en bij Tarieven je leverancier.\",\"nordpool_not_loaded\":\"Nord Pool van HA zelf is niet geladen, dus deze sensor geeft geen prijzen. Meestal komt dat doordat de Nord Pool-integratie uit HACS (dezelfde naam) hem vervangt. Kies die HACS-sensor, ingesteld zonder btw en opslag, of verwijder de HACS-versie, herstart HA en voeg Nord Pool opnieuw toe.\"},\"own\":\"Eigen tarieven\",\"options\":{\"single\":\"Eén sensor (afname − teruglevering)\",\"import_export\":\"Twee sensoren (afname en teruglevering)\",\"heat\":\"Verwarmen\",\"cool\":\"Koelen\",\"dry\":\"Drogen\",\"fan_only\":\"Ventileren\",\"heat_cool\":\"Verwarmen/koelen\",\"auto\":\"Automatisch\",\"off\":\"Uit\",\"curtail_off\":\"Uit (gaat naar het net, kost geld)\",\"curtail_external\":\"Ander systeem knijpt af\",\"curtail_zephyr\":\"ZEPHYR knijpt af\",\"indicative\":\"Indicatief (alleen tonen)\",\"use\":\"Meerekenen\",\"low\":\"Laag (voorzichtig)\",\"mid\":\"Midden\",\"1\":\"1 fase\",\"3\":\"3 fasen\",\"23\":\"23:00–07:00 (meest gebruikt)\",\"21\":\"21:00–07:00\",\"NL\":\"Nederland\",\"BE\":\"België\",\"VL\":\"Vlaanderen\",\"WAL\":\"Wallonië\",\"BRU\":\"Brussel\",\"sensor\":\"Sensor (jeroen.nl)\",\"dyntarnl\":\"DynTarNL\",\"epex\":\"EpexPredictor\",\"ha\":\"Zoals Home Assistant\",\"nl\":\"Nederlands\",\"en\":\"English\",\"holidays_nl\":\"Nederlandse feestdagen\",\"workday\":\"Workday-sensor\",\"caution_light\":\"Licht (30 %)\",\"caution_careful\":\"Voorzichtig (60 %)\",\"cbs\":\"Gemiddeld (CBS)\",\"own\":\"Eigen bedragen\",\"yes\":\"Ja\",\"no\":\"Nee\"},\"fields\":{\"min_soc\":{\"label\":\"Minimaal laadpercentage\",\"help\":\"Hieronder levert de accu niet meer.\",\"more\":\"Standaard 10 %, het advies van Zendure. Lager geeft meer bruikbare energie, maar dan kan de accu problemen krijgen met laden.\"},\"max_soc\":{\"label\":\"Maximaal laadpercentage\",\"help\":\"Hierboven laadt de accu niet verder.\",\"more\":\"Standaard 100 %: de hele accu is bruikbaar en de set haalt vanzelf geregeld 100 %. Daardoor klopt de SOC-meting weer en komen de cellen in balans.\"},\"p1_source\":{\"label\":\"Netmeting\",\"help\":\"Eén sensor met het netto vermogen, of afname en teruglevering apart.\",\"more\":\"De meter van je aansluiting: een P1-dongle (HomeWizard, DSMR), CT-klemmen (Shelly 3EM, Zendure 3CT) of een andere kWh-meter met vermogen. Kies Eén sensor als je meter één vermogen geeft dat negatief wordt bij teruglevering (meestal bij een P1-dongle zoals HomeWizard, of CT-klemmen). Kies Twee sensoren bij twee aparte sensoren (DSMR-integratie). Hoe vaker de meter meldt, hoe beter: DSMR 5 meldt elke seconde, DSMR 4 elke 10 s. Meldt de meter langer dan 10 s niets, dan stopt ZEPHYR veilig.\"},\"p1_entity\":{\"label\":\"Netmeter (netto)\",\"help\":\"Vermogen van het net: + = afname, − = teruglevering.\",\"more\":\"Een vermogenssensor in W of kW, positief bij afname. Bijvoorbeeld Active power van een HomeWizard P1-meter, of Totaal vermogen van een Shelly 3EM. Niet de kWh-teller.\"},\"p1_import_entity\":{\"label\":\"Netmeter afname\",\"help\":\"Vermogen dat uit het net komt.\",\"more\":\"Bijvoorbeeld Power consumption van de DSMR-integratie (in kW of W). ZEPHYR rekent zelf afname min teruglevering uit.\"},\"p1_export_entity\":{\"label\":\"Netmeter teruglevering\",\"help\":\"Vermogen dat naar het net gaat.\",\"more\":\"Bijvoorbeeld Power production van de DSMR-integratie. Hoort bij dezelfde meter als de afname-sensor.\"},\"price_entity\":{\"label\":\"Prijssensor\",\"help\":\"Kies de kale marktprijs (zonder btw en opslag): Nord Pool, ENTSO-E of EnergyZero. Je leverancier en zijn opslag kies je bij Tarieven.\",\"more\":\"Bijvoorbeeld de Nord Pool-integratie (Marketplace), de Nord Pool-integratie van HA, of de ENTSO-E-integratie (Marketplace; de sensor *Average electricity price*, met btw 0 en zonder prijssjabloon). Gebied NL, prijzen per kwartier zonder belasting: ZEPHYR telt opslag, belasting en btw zelf op. De prijzen van morgen komen rond 13:00. Zonder prijssensor maakt ZEPHYR geen plan en houdt hij alleen de meter op nul.\"},\"solar_forecast_entity\":{\"label\":\"Zonneverwachting\",\"help\":\"Bij Solcast: kies de sensor van vandaag of morgen; ZEPHYR vindt de andere dag zelf. Leeg: de zonneverwachting uit het Energie-dashboard van HA.\",\"more\":\"Aanrader: Solcast (gratis voor thuis), per half uur het nauwkeurigst. Kies Voorspelling vandaag of Voorspelling morgen; ZEPHYR leest de andere dag er zelf bij. Niet Resterend vandaag (dat heeft geen detail per half uur). Leeg laten werkt met elke bron in het Energie-dashboard (Forecast.Solar, Open-Meteo …), per uur. Zonder verwachting neemt de planner de opbrengst van gisteren.\"},\"cost_import_counters\":{\"label\":\"Tellers afname\",\"help\":\"De kWh-tellers van je slimme meter (tarief 1 en 2).\",\"more\":\"Kies beide kWh-tellers van je slimme meter: Energy consumption (tarif 1) en (tarif 2). Dat is preciezer dan het vermogen optellen. ZEPHYR gebruikt ze voor het kostenlogboek en de besparing.\"},\"cost_export_counters\":{\"label\":\"Tellers teruglevering\",\"help\":\"De kWh-tellers voor teruglevering (tarief 1 en 2).\",\"more\":\"Kies beide terugleveringstellers: Energy production (tarif 1) en (tarif 2). Voor het kostenlogboek.\"},\"tariff_supplier\":{\"label\":\"Energieleverancier\",\"help\":\"Je leverancier uit de centrale tarieventabel, of eigen tarieven.\",\"more\":\"Staat je leverancier in de lijst, kies die: energiebelasting, btw, opslagen en zonnebonus komen dan uit de tabel en lopen mee met nieuwe tarieven. Elke opslag hieronder kun je overschrijven. Staat hij er niet in, kies Eigen tarieven en vul je opslagen in.\"},\"tariff_markup_import\":{\"label\":\"Inkoopvergoeding\",\"help\":\"Bovenop de marktprijs, zonder btw. Leeg = de tabel.\",\"more\":\"Wat de leverancier per kWh bovenop de marktprijs rekent, zonder btw. Leeg: de waarde van je leverancier uit de tabel (die staat erbij, met bron en datum). Bij Eigen tarieven: leeg = 0.\"},\"tariff_markup_export\":{\"label\":\"Opslag teruglevering\",\"help\":\"Bij de marktprijs opgeteld (negatief = kosten), zonder btw. Leeg = de tabel.\",\"more\":\"Wat je per teruggeleverde kWh bovenop de marktprijs krijgt, zonder btw. Houdt je leverancier iets in (verkoopvergoeding), vul het negatief in, bijv. −0,02. Leeg: de waarde uit de tabel.\"},\"tariff_markup_export_in_saldo\":{\"label\":\"Opslag teruglevering binnen saldering\",\"help\":\"Tot 2027, zonder btw. Leeg = de tabel.\",\"more\":\"Wat je per teruggeleverde kWh binnen de saldering bovenop de marktprijs krijgt, zonder btw. Meestal gelijk aan de inkoopvergoeding (de leverancier geeft die terug). Leeg: de waarde uit de tabel, anders de inkoopvergoeding.\"},\"tariff_solar_bonus\":{\"label\":\"Zonnebonus (%)\",\"help\":\"Je eigen percentage van de zonnebonus van je leverancier, zoals op de afrekening. Leeg = de tabel.\",\"more\":\"Alleen bij een leverancier met een zonnebonus (bijv. Frank Energie met Slim Terugleveren: ongeveer 15 %, geen vast percentage). Zie je op de afrekening een ander percentage, vul dat hier in. Leeg: de waarde uit de tabel.\"},\"tariff_contract_start\":{\"label\":\"Startdatum contract\",\"help\":\"Start van je dynamische contract op dit adres.\",\"more\":\"Je leverancier geeft de zonnebonus over de eerste kWh's teruglevering per leveringsjaar: 12 maanden vanaf de start van je dynamische contract op dit adres. ZEPHYR telt je teruglevering vanaf die dag en rekent zonder bonus zodra de grens bereikt is. Leeg: ZEPHYR rekent met de bonus alsof de grens nog niet bereikt is.\"},\"tariff_certificates_kwh\":{\"label\":\"Certificaten groene stroom en WKK\",\"help\":\"Bijdrage van je leverancier per kWh, zonder btw.\",\"more\":\"Vlaamse leveranciers rekenen per kWh een bijdrage voor groenestroom- en WKK-certificaten, meestal rond 1,5 ct/kWh (0,015 €/kWh). Je vindt hem op de tariefkaart. Leeg: de waarde uit de tarieventabel.\"},\"tariff_fixed_import\":{\"label\":\"Vaste prijs voor verbruik\",\"help\":\"Je betaalt een vaste energieprijs per kWh (geen Belpex). Die vul je in bij Energieprijs per kWh.\",\"more\":\"Met een vaste prijs voor verbruik rekent ZEPHYR zonder Belpex voor afname (factor 0). Vul je energieprijs per kWh in bij *Energieprijs per kWh*, zonder btw zoals op de tariefkaart (een prijs met 6 % btw deel je door 1,06). Netkosten, heffingen en het capaciteitstarief van je netgebied komen uit de tarieventabel. Je injectie blijft op Belpex: vul daarvoor de factor en de opslag van je injectieformule in. Kies als leverancier *Eigen opslagen*, of een Vlaamse leverancier en vul de bedragen van je eigen contract in.\"},\"tariff_factor\":{\"label\":\"Factor op Belpex (afname)\",\"help\":\"België: de factor op Belpex in je afnameformule, bijvoorbeeld 1,05. Leeg: de waarde uit de tarieventabel.\",\"more\":\"Je afnameprijs is factor × Belpex + inkoopvergoeding. Bij een vaste prijs voor verbruik is de factor 0.\"},\"tariff_factor_export\":{\"label\":\"Factor op Belpex (injectie)\",\"help\":\"België: de factor op Belpex in je injectieformule, bijvoorbeeld 0,95. Leeg: de waarde uit de tarieventabel.\",\"more\":\"Je injectieprijs is factor × Belpex + opslag teruglevering (een inhouding is negatief). Leeg bij *Eigen opslagen*: dezelfde factor als voor afname.\"},\"tariff_fixed_per_day\":{\"label\":\"Vaste vergoeding per dag (€)\",\"help\":\"België: de vaste vergoeding van je leverancier per dag, excl. btw (jaarbedrag gedeeld door 365). Leeg: de waarde uit de tarieventabel.\",\"more\":\"Staat op je tariefkaart meestal per jaar of per maand: deel door 365, of door 30,4. Zonder btw, of incl. btw gedeeld door 1,06.\"},\"tariff_fixed_month\":{\"label\":\"Vaste kosten per maand\",\"help\":\"Leveringskosten en netbeheerkosten, min de vermindering energiebelasting.\",\"more\":\"Vaste leveringskosten + netbeheerkosten − vermindering energiebelasting, per maand en inclusief btw. Staat op je jaarafrekening of tariefkaart. Alleen voor het kostenlogboek; verandert het plan niet.\"},\"tariff_advance_month\":{\"label\":\"Termijnbedrag per maand\",\"help\":\"Je maandelijkse voorschot.\",\"more\":\"Het bedrag dat je elke maand vooruitbetaalt aan je energieleverancier, inclusief btw. Op Besparing zie je of de rekening deze maand naar verwachting lager of hoger uitkomt. Leeg = niet vergelijken.\"},\"plan_wear_cost\":{\"label\":\"Slijtagekosten\",\"help\":\"Per kWh door de accu.\",\"more\":\"Standaard € 0,01 per kWh. Samen met de kosten per laadstart was dat bij terugrekenen op het vorige jaar het goedkoopst, slijtage meegerekend. De volle slijtage is ongeveer de aanschafprijs gedeeld door wat de accu in zijn leven levert (bijv. € 3.000 / 6.000 cycli / 10 kWh ≈ € 0,05). Hoger = de accu werkt alleen bij grotere prijsverschillen.\"},\"plan_grid_charge_cost\":{\"label\":\"Drempel laden uit het net\",\"help\":\"Minimale winst per kWh om uit het net te laden.\",\"more\":\"Standaard € 0,01. Laden uit het net gebeurt alleen als het per kWh minstens zoveel oplevert, na verlies en slijtage. Hoger = minder vaak laden uit het net voor een klein voordeel.\"},\"plan_charge_start_cost\":{\"label\":\"Kosten per laadstart\",\"help\":\"Per start van laden uit het net.\",\"more\":\"Standaard € 0,01. Telt alleen mee in de keuze van de planner, niet in de kosten. Een aaneengesloten laadblok betaalt hem één keer, losse blokjes elk opnieuw. Hoger = minder losse laadblokjes.\"},\"plan_allow_export\":{\"label\":\"Overschot slim terugleveren\",\"help\":\"ZEPHYR mag stroom uit de accu aan het net leveren als dat meer oplevert dan het later kost.\",\"more\":\"Twee momenten. Komen er negatieve prijzen aan, dan levert ZEPHYR de accu vooraf leeg op de duurste momenten en laadt hij hem tijdens de negatieve prijzen vol. Zit er meer in de accu dan nodig is tot de zon het overneemt (bijvoorbeeld 50 % terwijl 20 % genoeg is), dan levert hij het verschil terug, alleen als de verwachting zeker genoeg is. Hij rekent met ± 15 % verlies en slijtage. Sinds de saldering is gestopt (2027) kan het lonen op dagen met negatieve prijzen. Standaard uit.\"},\"plan_load_margin\":{\"label\":\"Laadmarge\",\"help\":\"De planner rekent met meer verbruik dan hij geleerd heeft.\",\"more\":\"Standaard 0 %; 5–15 % als de accu op drukke avonden te vroeg leeg is. De planner rekent dan met zoveel meer verbruik dan geleerd.\"},\"plan_buffer\":{\"label\":\"Buffer\",\"help\":\"Deel van de accu dat de planner niet inplant.\",\"more\":\"Standaard 0 %; bijv. 10 % als je een reserve wilt voor onverwacht verbruik. De planner plant dit deel niet in; de regelaar mag het wel gebruiken als het verbruik hoger uitvalt. Daarna vult de planner het bij als dat goedkoop kan.\"},\"plan_buffer_release\":{\"label\":\"Buffer gebruiken als goedkoop bijladen kan binnen\",\"help\":\"Uren: valt er binnen deze tijd goedkoop bij te laden, dan mag het plan de buffer gebruiken. 0 = nooit.\",\"more\":\"Standaard 8 uur. Op een dure avond levert de accu dan ook uit de buffer, als er binnen deze tijd zo goedkoop bijgeladen kan worden dat het loont (ook na rendement, slijtage en € 0,05 marge). Het plan laadt de buffer daarna weer bij. 0 = de buffer blijft altijd staan.\"},\"vacation_when_away\":{\"label\":\"Vakantie als niemand thuis is\",\"help\":\"Vanzelf aan na 24 uur zonder iemand thuis.\",\"more\":\"Na 24 uur zonder iemand thuis (zone.home = 0) gaat vakantie vanzelf aan: de planner rekent dan met weinig verbruik. Uit zodra er iemand terug is. Werkt alleen als telefoons met de HA-app hun locatie delen.\"},\"vacation_calendar\":{\"label\":\"Vakantie-agenda\",\"help\":\"Een agenda met je vakanties: elke afspraak erin is vakantie.\",\"more\":\"Kies een agenda met alleen je vakanties (een lokale agenda, of een van Google of CalDAV). ZEPHYR leest elk kwartier de komende drie weken: tijdens een afspraak staat vakantie aan, en de planner ziet al wanneer je vertrekt en terugkomt. Zo laadt hij niet voor dagen dat er niemand thuis is, en op tijd voor de terugkomst.\"},\"workday_entity\":{\"label\":\"Werkdagsensor\",\"help\":\"Feestdagen tellen als weekenddag.\",\"more\":\"Installeer de integratie Workday (land NL) en kies de sensor. Dan tellen feestdagen als weekenddag in het verbruiksprofiel. Zonder sensor zijn maandag t/m vrijdag werkdagen.\"},\"curtail_negative\":{\"label\":\"Zonne-overschot bij een lage of negatieve prijs\",\"help\":\"Wat er met zonne-overschot gebeurt als de terugleverprijs onder nul is (bij ZEPHYR: onder de drempel die je hieronder kiest). Uit: het gaat het net op en kost geld, de planner maakt eerst ruimte in de accu. Ander systeem: een omvormerbegrenzer knijpt zelf af. ZEPHYR: ZEPHYR blokkeert teruglevering van de eigen panelen van de sets en knijpt de omvormers hieronder af.\",\"more\":\"Sinds de saldering is gestopt (2027) is de terugleverprijs op zonnige middagen in voorjaar en zomer vaak negatief. Kies ZEPHYR als je omvormer via HA te begrenzen is (bijv. SolarEdge via Modbus), Ander systeem als iets anders dat al doet.\"},\"solar_energy_entities\":{\"label\":\"Tellers zonnepanelen\",\"help\":\"Oplopende kWh-tellers van je omvormers; meerdere worden opgeteld.\",\"more\":\"De oplopende kWh-tellers van je omvormers, bijv. Lifetime energy van SolarEdge; meerdere (omvormer plus micro-omvormers) worden opgeteld. Dezelfde als in het Energie-dashboard bij Zonnepanelen. Gebruikt voor het huisverbruik, het kostenlogboek en het bijstellen van de zonneverwachting. Is één teller even onbekend, dan slaat ZEPHYR die meting over.\"},\"solar_power_entities\":{\"label\":\"Vermogen zonnepanelen\",\"help\":\"Vermogenssensoren (W) van je omvormers; meerdere worden opgeteld.\",\"more\":\"Vermogen in W van omvormers die niet aan een Zendure-set hangen, bijv. AC power van SolarEdge; meerdere worden opgeteld. Niet de PV van de Zendure-set zelf: die leest ZEPHYR al. Een omvormer op de PV-IN AC-poort van een SolarFlow Mix hoort hier wel bij: de set voert dat vermogen alleen door. Leeg: ZEPHYR schat het uit de tellers van de zonnepanelen (grover, loopt achter).\"},\"curtail_in_shadow\":{\"label\":\"Ook afknijpen in schaduwmodus\",\"help\":\"Uit: in schaduwmodus berekent ZEPHYR het afknijpen alleen en schrijft niets naar de omvormer.\",\"more\":\"Zet aan als een ander systeem de accu stuurt en ZEPHYR alleen de omvormer afknijpt. Boven de drempel laat ZEPHYR de omvormer met rust. Een begrenzing die hij zelf heeft gezet, zet hij terug naar 100 %; een schakelaar zet hij alleen om als de prijs omslaat.\"},\"calibration_days\":{\"label\":\"Kalibreren na (dagen)\",\"help\":\"Na zoveel dagen zonder 100 % laadt de planner de accu vol en laat hij de set kalibreren.\",\"more\":\"Standaard 21 dagen; 0 = uit. Hoe langer de accu niet vol was, hoe verder de accupacks uit elkaar lopen. Vanaf de helft van deze dagen zoekt de planner een goedkoop moment of zon om vol te laden; op de laatste dag moet het.\"},\"price_forecast_entity\":{\"label\":\"Sensor met prijsvoorspelling\",\"help\":\"Optioneel: een sensor van jeroen.nl of DynTarNL, om voorbij de bekende prijzen te kijken.\",\"more\":\"Installeer ha-jeroen-nl (met je eigen API-sleutel van jeroen.nl) of DynTarNL (zonder sleutel), allebei uit de Marketplace, en kies hier een sensor van die integratie. Met een DynTarNL-sensor rekent de planner met de verwachting van DynTarNL. ZEPHYR haalt zelf niets op bij jeroen.nl of DynTarNL. Alleen voorspelde kwartieren na de laatste bekende prijs worden gebruikt; de bekende prijzen blijven leidend. Zijn beide integraties geïnstalleerd, dan houdt ZEPHYR bij welke voorspelling beter was (Diagnose).\"},\"price_forecast_source\":{\"label\":\"Bron prijsvoorspelling\",\"help\":\"Waar de voorspelling voorbij de bekende prijzen vandaan komt: een sensor (jeroen.nl), DynTarNL of EpexPredictor.\",\"more\":\"Sensor: kies hieronder een sensor met een voorspelling, zoals die van ha-jeroen-nl (met je eigen API-sleutel; NL of EN, de naam maakt niet uit). DynTarNL: ZEPHYR vraagt de voorspelling elk uur aan de DynTarNL-integratie (zonder sleutel); een sensor kiezen hoeft niet. EpexPredictor: ZEPHYR haalt elke 6 uur de gratis publieke voorspelling op (geen installatie, geen garantie). De lijst toont per bron hoe ver vooruit hij kijkt en, na een paar dagen, hoe goed hij bij jou voorspelde.\"},\"price_forecast_mode\":{\"label\":\"Gebruik in het plan\",\"help\":\"Indicatief: het plan blijft gelijk. Meerekenen: de planner plant met de voorspelling.\",\"more\":\"Indicatief: de diagnose vergelijkt het plan met en zonder voorspelling. Meerekenen: de planner kijkt ook naar de voorspelde dagen (standaard de dag na de bekende prijzen, dus na ongeveer 13:00 overmorgen). Het niveau van de voorspelling kan ernaast zitten, de tendens is meestal duidelijk; met de waarde Laag blijft de planner voorzichtig. Blokken op voorspelde kwartieren blijven indicatief en tellen niet mee in de totalen. Na ongeveer 6 weken kan ZEPHYR met de opgeslagen voorspellingen terugrekenen hoe goed ze waren.\"},\"price_forecast_days\":{\"label\":\"Voorspelde dagen\",\"help\":\"Hoeveel dagen voorbij de laatste bekende prijs.\",\"more\":\"Standaard 1: vóór ongeveer 13:00 staat de voorspelling in voor morgen; daarna komt overmorgen erbij. 0 = de voorspelling alleen opslaan voor de kwaliteitscijfers.\"},\"price_forecast_value\":{\"label\":\"Waarde uit de band\",\"help\":\"Laag is voorzichtig: niet laden op een optimistische verwachting.\",\"more\":\"jeroen.nl geeft een band van 80 % (p10–p90). Laag gebruikt p10 voor inkoop en teruglevering, zodat de planner niet laadt of energie vasthoudt voor een piek die misschien niet komt. Midden gebruikt de verwachte waarde. Zonder band geldt de verwachte waarde.\"},\"price_forecast_anchor\":{\"label\":\"Aansluiten op bekende prijzen\",\"help\":\"Verwachting naar het niveau van de laatste echte prijzen.\",\"more\":\"Een verwachting van gisteren kan een dag te hoog of te laag zitten. ZEPHYR meet het verschil tussen de laatste 6 uur echte prijzen en wat de verwachting voor die uren zei, en schuift de verwachting daarmee op: het volle verschil bij het eerste onbekende kwartier, na 24 uur niets meer. Zo maakt de prijs om middernacht geen sprong. Uit: ZEPHYR meet alleen of het zou helpen (diagnose: mean_error_anchored).\"},\"price_forecast_epex\":{\"label\":\"EpexPredictor meten\",\"help\":\"Een extra prijsverwachting, alleen gemeten.\",\"more\":\"EpexPredictor is een open-source voorspelling van de EPEX-prijs op weer, wind en zon (github.com/b3nn0/EpexPredictor). Aan: ZEPHYR vraagt elke 6 uur de verwachting op bij de gratis openbare dienst en slaat één berekening per dag op. In Diagnose staat hij naast jeroen.nl en DynTarNL, gemeten op dezelfde kwartieren. De planner gebruikt hem niet. Na 14 dagen zie je welke bron het best werkt. De dienst geeft geen garantie en kan stoppen.\"},\"p1_l1_entity\":{\"label\":\"Vermogen fase L1\",\"help\":\"Optioneel: vermogen op fase L1. Bij twee sensoren van de netmeter de afname op L1.\",\"more\":\"Alleen voor de diagnose (wat het net per fase doet als sets schakelen) en later om de fase van elke set te herkennen. Bijvoorbeeld Power consumption phase L1 van de DSMR-integratie, of Active power L1 van een HomeWizard-meter.\"},\"p1_l1_export_entity\":{\"label\":\"Teruglevering fase L1\",\"help\":\"Optioneel: vermogen naar het net op fase L1.\",\"more\":\"Hoort bij de afname-sensor van dezelfde fase, bijvoorbeeld Power production phase L1 van de DSMR-integratie.\"},\"p1_l2_entity\":{\"label\":\"Vermogen fase L2\",\"help\":\"Optioneel: vermogen op fase L2. Bij twee sensoren van de netmeter de afname op L2.\",\"more\":\"Alleen voor de diagnose (wat het net per fase doet als sets schakelen) en later om de fase van elke set te herkennen. Bijvoorbeeld Power consumption phase L2 van de DSMR-integratie, of Active power L2 van een HomeWizard-meter.\"},\"p1_l2_export_entity\":{\"label\":\"Teruglevering fase L2\",\"help\":\"Optioneel: vermogen naar het net op fase L2.\",\"more\":\"Hoort bij de afname-sensor van dezelfde fase, bijvoorbeeld Power production phase L2 van de DSMR-integratie.\"},\"p1_l3_entity\":{\"label\":\"Vermogen fase L3\",\"help\":\"Optioneel: vermogen op fase L3. Bij twee sensoren van de netmeter de afname op L3.\",\"more\":\"Alleen voor de diagnose (wat het net per fase doet als sets schakelen) en later om de fase van elke set te herkennen. Bijvoorbeeld Power consumption phase L3 van de DSMR-integratie, of Active power L3 van een HomeWizard-meter.\"},\"p1_l3_export_entity\":{\"label\":\"Teruglevering fase L3\",\"help\":\"Optioneel: vermogen naar het net op fase L3.\",\"more\":\"Hoort bij de afname-sensor van dezelfde fase, bijvoorbeeld Power production phase L3 van de DSMR-integratie.\"},\"grid_phases\":{\"label\":\"Aansluiting\",\"help\":\"Hoeveel fasen je netaansluiting heeft.\",\"more\":\"Staat op de meter of in de meterkast: 1×35 A is 1 fase, 3×25 A is 3 fasen. Bij 3 fasen kun je per fase een sensor kiezen; die gebruikt ZEPHYR voor de diagnose en later om de fase van elke set te herkennen.\"},\"target_grid_deliver\":{\"label\":\"Doelwaarde net bij leveren\",\"help\":\"Waar de accu op mikt terwijl hij levert. Een klein positief getal houdt je meter aan de afnamekant.\",\"more\":\"Standaard +5 W. Zie ook de uitleg bij Doel op het net.\"},\"target_grid_charge\":{\"label\":\"Doelwaarde net bij laden\",\"help\":\"Waar de accu op mikt terwijl hij met zon laadt. Negatief = een klein beetje teruglevering, zodat er geen netstroom de accu in gaat.\",\"more\":\"Standaard −30 W. Boven 0 laadt de accu voor dat aantal watt uit het net.\"},\"max_charge_power\":{\"label\":\"Max. laadvermogen (totaal)\",\"help\":\"Alle sets samen, in W. Leeg = automatisch: de som van wat de sets melden.\",\"more\":\"Handig om onder de groep- of hoofdzekering te blijven. ZEPHYR verdeelt dit totaal over de sets; elke set houdt zijn eigen maximum. Ook beschikbaar als entiteit (0 = automatisch), zodat een automatisering het kan aanpassen.\"},\"max_deliver_power\":{\"label\":\"Max. leververmogen (totaal)\",\"help\":\"Alle sets samen, in W. Leeg = automatisch: de som van wat de sets melden.\",\"more\":\"ZEPHYR verdeelt dit totaal over de sets; elke set houdt zijn eigen maximum. Ook als entiteit (0 = automatisch).\"},\"solar_start_power\":{\"label\":\"Startdrempel\",\"help\":\"Gemiddeld overschot voordat het laden begint.\",\"more\":\"Gemiddeld overschot over het startvenster voordat het laden begint. Standaard 250 W. 0 = starten zodra het overschot boven het minimaal vermogen ligt.\"},\"solar_start_window\":{\"label\":\"Startvenster\",\"help\":\"Over hoeveel seconden het overschot wordt gemiddeld.\",\"more\":\"Over hoeveel seconden het overschot wordt gemiddeld. Standaard 30 s. Langer = rustiger, maar later starten bij een korte zonnige periode.\"},\"solar_stop_delay\":{\"label\":\"Stopvertraging\",\"help\":\"Hoe lang je meer dan 50 W afneemt voordat het laden stopt.\",\"more\":\"Hoe lang je meer dan 50 W afneemt voordat het laden stopt. Een korte dip zet het laden op het minimum in plaats van uit. Standaard 30 s. 0 = meteen stoppen.\"},\"solar_min_on\":{\"label\":\"Minimale aan-tijd\",\"help\":\"Na een start blijft de accu minstens zo lang laden.\",\"more\":\"Na een start blijft de accu minstens zo lang laden (op het minimum). Vol of een wissel in het plan stopt het laden wel. Standaard 5 min; 0 = uit.\"},\"main_fuse\":{\"label\":\"Hoofdzekering\",\"help\":\"Ampère per fase van je hoofdzekering. Leeg = volgens je aansluiting: 35 A bij 1 fase, 25 A bij 3 fasen.\",\"more\":\"Staat op de meter of in de meterkast; in Nederland meestal 1 × 35 A of 3 × 25 A. Alleen tijdens laden uit het net (volgens het plan of met Snel laden): ZEPHYR houdt de stroom per fase onder hoofdzekering × marge. Gaat het huis er langer dan 5 s boven, dan laadt de accu minder; na 60 s rustig weer stapsgewijs meer. ZEPHYR verlaagt alleen het eigen laden; wat het huis zelf trekt, kan het niet begrenzen.\"},\"fuse_margin\":{\"label\":\"Marge op de zekering\",\"help\":\"Welk deel van de hoofdzekering ZEPHYR mag gebruiken bij laden uit het net.\",\"more\":\"Standaard 90 %. Bij 35 A is dat 31,5 A, ongeveer 7,25 kW op één fase. Geldt alleen tijdens laden uit het net.\"},\"max_grid_import\":{\"label\":\"Maximale netafname\",\"help\":\"Optioneel, in W: de totale afname die ZEPHYR niet overschrijdt tijdens laden uit het net. Leeg = geen grens.\",\"more\":\"Tijdens laden uit het net houdt ZEPHYR de totale afname (huis + accu) onder deze waarde door minder te laden. ZEPHYR verlaagt alleen het eigen laden: wat het huis of een laadpaal zelf trekt, kan het niet begrenzen. De hoofdzekering wordt altijd bewaakt (leeg = 35 A bij 1 fase, 25 A bij 3 fasen, × de marge); de laagste grens telt. Bij een capaciteitstarief voorkomt dit dat de accu je piek verhoogt; het verlaagt de piek niet. Voorbeeld: 1 × 35 A ≈ 7.000 W met marge; laadt je auto met 7,4 kW, vul dan bijv. 7.000 W in.\"},\"swap_kwh\":{\"label\":\"Minimaal verschil om te wisselen\",\"help\":\"Een set die stilstaat neemt het werk pas over als hij zoveel kWh meer inhoud heeft (leveren) of minder (laden), en minstens 5 procentpunt verschilt. Dit voorkomt steeds wisselen: elke wissel is een start. Geldt niet voor de voorkeursset.\",\"more\":\"Voorbeeld: twee sets van 1,92 kWh. Set A levert en staat op 50 % (0,96 kWh), set B staat stil op 72 % (1,38 kWh): 0,42 kWh en 22 procentpunt verschil, B neemt het over. Op 65 % (0,08 kWh verschil) gebeurt er nog niets. Met 0,4 kWh wisselen drie sets van 1,92 kWh bij 200 W nachtverbruik ongeveer 3 keer per nacht in plaats van zo'n 19 keer. 0 = alleen de 5 procentpunt.\"},\"group_fuse\":{\"label\":\"Groep van de sets\",\"help\":\"Leeg: per fase een groep van 16 A (sets op verschillende fasen zitten nooit op één groep). Ingevuld, zonder groepen bij Sets: alle sets samen op één groep met dit aantal ampère.\",\"more\":\"Geef je de sets bij Sets een groep (A–D), dan delen de sets in dezelfde groep hun zekering, en is dit getal de zekering per groep. Sets met een onbekende fase tellen samen als één groep. Per groep laden en leveren de sets samen niet meer dan groep × 230 V × marge (16 A: ongeveer 3,7 kW bij 100 %).\"},\"group_l1_current_entity\":{\"label\":\"Stroom L1 van de groep van de sets\",\"help\":\"Een stroomsensor op L1 van de groep van de sets. Ander verbruik op die groep verlaagt wat de sets mogen laden.\",\"more\":\"Bijvoorbeeld als de sets hun groep delen met een laadpaal. ZEPHYR haalt het AC-vermogen van de sets op die fase van de meting af; de rest is een andere verbruiker, en de sets geven die ruimte. Sets met een onbekende fase worden niet afgetrokken (voorzichtig). Alleen met *Groep van de sets* ingevuld.\"},\"group_l2_current_entity\":{\"label\":\"Stroom L2 van de groep van de sets\",\"help\":\"Een stroomsensor op L2 van de groep van de sets. Ander verbruik op die groep verlaagt wat de sets mogen laden.\",\"more\":\"Bijvoorbeeld als de sets hun groep delen met een laadpaal. ZEPHYR haalt het AC-vermogen van de sets op die fase van de meting af; de rest is een andere verbruiker, en de sets geven die ruimte. Sets met een onbekende fase worden niet afgetrokken (voorzichtig). Alleen met *Groep van de sets* ingevuld.\"},\"group_l3_current_entity\":{\"label\":\"Stroom L3 van de groep van de sets\",\"help\":\"Een stroomsensor op L3 van de groep van de sets. Ander verbruik op die groep verlaagt wat de sets mogen laden.\",\"more\":\"Bijvoorbeeld als de sets hun groep delen met een laadpaal. ZEPHYR haalt het AC-vermogen van de sets op die fase van de meting af; de rest is een andere verbruiker, en de sets geven die ruimte. Sets met een onbekende fase worden niet afgetrokken (voorzichtig). Alleen met *Groep van de sets* ingevuld.\"},\"p1_l1_current_entity\":{\"label\":\"Stroom fase L1\",\"help\":\"Optioneel: de stroom (A) op fase L1, bijv. Stroom fase 1 van de HomeWizard P1.\",\"more\":\"Het nauwkeurigst voor de bewaking van de hoofdzekering. Zonder stroomsensor rekent ZEPHYR vermogen ÷ spanning.\"},\"p1_l2_current_entity\":{\"label\":\"Stroom fase L2\",\"help\":\"Optioneel: de stroom (A) op fase L2.\",\"more\":\"Zie Stroom fase L1.\"},\"p1_l3_current_entity\":{\"label\":\"Stroom fase L3\",\"help\":\"Optioneel: de stroom (A) op fase L3.\",\"more\":\"Zie Stroom fase L1.\"},\"p1_l1_voltage_entity\":{\"label\":\"Spanning fase L1\",\"help\":\"Optioneel: de spanning (V) op fase L1.\",\"more\":\"Zonder stroomsensor rekent ZEPHYR de stroom als vermogen ÷ deze spanning; zonder spanning met 230 V.\"},\"p1_l2_voltage_entity\":{\"label\":\"Spanning fase L2\",\"help\":\"Optioneel: de spanning (V) op fase L2.\",\"more\":\"Zie Spanning fase L1.\"},\"p1_l3_voltage_entity\":{\"label\":\"Spanning fase L3\",\"help\":\"Optioneel: de spanning (V) op fase L3.\",\"more\":\"Zie Spanning fase L1.\"},\"tariff_fixed_supply\":{\"label\":\"Leveringstarief (incl. btw)\",\"help\":\"Per kWh, zoals op je tariefkaart (normaal of enkeltarief), zonder energiebelasting.\",\"more\":\"Vul de bedragen per kWh uit je contract of tariefkaart in. Het leveringstarief is zonder energiebelasting; die rekent ZEPHYR zelf mee (uit de tarieventabel, ook de wijziging van 2027). ZEPHYR rekent de btw eruit met het tarief van die dag.\"},\"tariff_fixed_supply_offpeak\":{\"label\":\"Daltarief (incl. btw)\",\"help\":\"Optioneel: per kWh in de daluren. Leeg = enkeltarief.\",\"more\":\"Wanneer het daltarief geldt, stel je in bij Daluren.\"},\"tariff_offpeak_from\":{\"label\":\"Daluren\",\"help\":\"Wanneer het daltarief geldt op werkdagen; het weekend is altijd dal.\",\"more\":\"De meeste netbeheerders: 23:00–07:00. Sommige leveranciers rekenen 21:00–07:00. Feestdagen stel je hieronder in.\"},\"tariff_offpeak_holidays\":{\"label\":\"Feestdagen\",\"help\":\"Of het daltarief ook op feestdagen de hele dag geldt.\",\"more\":\"Bij de meeste netbeheerders niet. Staat je meter op feestdagen wel op dal, kies dan de Nederlandse feestdagen (Nieuwjaar, Tweede Paasdag, Koningsdag, Hemelvaart, Tweede Pinksterdag, Eerste en Tweede Kerstdag) of je Workday-sensor.\"},\"tariff_workday_entity\":{\"label\":\"Workday-sensor\",\"help\":\"Alleen bij Feestdagen → Workday-sensor: de sensor van de Workday-integratie. Een dag die geen werkdag is, telt de hele dag als dal.\",\"more\":\"ZEPHYR vraagt het elk uur na voor vandaag en de dagen die het plan vooruitkijkt.\"},\"tariff_fixed_feed_in\":{\"label\":\"Terugleververgoeding\",\"help\":\"Wat je per teruggeleverde kWh ontvangt. Leeg = nog onbekend.\",\"more\":\"Zonder vergoeding rekent ZEPHYR teruglevering op € 0 en vraagt hij erom. Er komt geen btw bij.\"},\"tariff_fixed_feed_in_cost\":{\"label\":\"Terugleverkosten (incl. btw)\",\"help\":\"Optioneel: kosten per teruggeleverde kWh. Leeg = 0.\",\"more\":\"Rekent je leverancier terugleverkosten als vast bedrag per maand of per staffel, laat dit veld dan leeg.\"},\"tariff_battery_tax_relief\":{\"label\":\"Leverancier corrigeert de dubbele energiebelasting\",\"help\":\"Automatisch (wat bekend is van je leverancier), ja of nee.\",\"more\":\"Vanaf 2027 mogen leveranciers de energiebelasting terugbetalen op netstroom die je batterij laadt en later teruglevert. Bijna altijd met een voorwaarde: de batterij gekoppeld bij de leverancier, of aangestuurd door de leverancier, of een batterij van de leverancier zelf. ZEPHYR stuurt je batterij zelf aan, dus dan krijg je de correctie meestal niet. Kies Ja alleen als je leverancier het voor jou verrekent. ZEPHYR toont de verwachte terugbetaling dan apart bij Besparing; in de kosten per kwartier telt hij niet mee, want je leverancier verrekent achteraf.\"},\"compare_fixed_source\":{\"label\":\"Vergelijk met een vast contract\",\"help\":\"Gemiddeld (CBS), je eigen bedragen, of uit.\",\"more\":\"Besparing en de energierekening laten zien wat een vast contract had gekost, en het verschil met wat je echt betaalde. Gemiddeld (CBS): het gemiddelde leveringstarief voor consumenten van die maand (vaste en variabele contracten samen, geen daltarief, geen terugleververgoeding en geen terugleverkosten), met je eigen vaste kosten. Eigen bedragen: vul hieronder het contract in. ZEPHYR rekent het vaste contract over je stroom zonder accu: met een vaste prijs levert handelen met de accu niets op.\"},\"compare_fixed_supply\":{\"label\":\"Vergelijk met vast: leveringstarief (incl. btw, zonder energiebelasting)\",\"help\":\"Per kWh, zoals op de tariefkaart: met btw, zonder energiebelasting. Leeg = geen vergelijking.\",\"more\":\"Op veel tariefkaarten staat het leveringstarief los van de energiebelasting; neem het bedrag zonder energiebelasting, want die rekent ZEPHYR zelf mee (net als btw). Staat er alleen een totaal met energiebelasting, trek die er dan af. Alleen met Nederlandse tarieven en een dynamisch contract.\"},\"compare_fixed_supply_offpeak\":{\"label\":\"Vergelijk met vast: daltarief (incl. btw)\",\"help\":\"Optioneel: per kWh in de daluren. Leeg = enkeltarief.\",\"more\":\"De daluren: werkdagen van 23:00 tot 07:00 en het hele weekend.\"},\"compare_fixed_feed_in\":{\"label\":\"Vergelijk met vast: terugleververgoeding\",\"help\":\"Optioneel: per teruggeleverde kWh, zoals je die krijgt. Leeg = 0.\",\"more\":\"Deze vergoeding geldt voor alles wat je teruglevert. Tot 2027 gold hij door de saldering alleen voor wat je meer terugleverde dan je verbruikte.\"},\"compare_fixed_feed_in_cost\":{\"label\":\"Vergelijk met vast: terugleverkosten (incl. btw)\",\"help\":\"Optioneel: kosten per teruggeleverde kWh. Leeg = 0.\",\"more\":\"Vanaf 2027 rekenen veel vaste contracten terugleverkosten per kWh.\"},\"compare_fixed_month\":{\"label\":\"Vergelijk met vast: vaste kosten per maand\",\"help\":\"Optioneel: de vaste kosten van dat contract per maand. Leeg = dezelfde als die van jou.\",\"more\":\"Netbeheerkosten en vermindering energiebelasting zijn bij elk contract gelijk; vul hier het totaal in zoals bij je eigen vaste kosten, met de vaste leveringskosten van het andere contract.\"},\"min_power_deliver\":{\"label\":\"Minimaal leververmogen\",\"help\":\"Optioneel, in W: hieronder stopt de set met leveren. Leeg = de standaard van het model.\",\"more\":\"Een set levert pas stabiel boven een bepaald vermogen. Daaronder stopt ZEPHYR de set in plaats van te blijven zweven. De standaard komt uit het model (2400 AC+: 50 W leveren, 100 W laden; onbekend: 100 W). Een waarde onder het minimum van het model wordt geweigerd.\"},\"min_power_charge\":{\"label\":\"Minimaal laadvermogen\",\"help\":\"Optioneel, in W: hieronder stopt de set met laden. Leeg = de standaard van het model.\",\"more\":\"Laden heeft vaak meer nodig dan leveren voordat het stabiel loopt. De standaard komt uit het model (2400 AC+: 100 W). Een waarde onder het minimum van het model wordt geweigerd.\"},\"min_power_restart_margin\":{\"label\":\"Herstartmarge\",\"help\":\"In W: na een stop moet de vraag zoveel boven het minimaal vermogen liggen voordat de set weer start.\",\"more\":\"Voorkomt steeds aan- en uitschakelen rond het minimaal vermogen. Met 100 W minimaal vermogen en 50 W marge start de set weer bij 150 W. 0 = geen marge.\"},\"all_sets_active\":{\"label\":\"Alle sets tegelijk laten werken\",\"help\":\"Uit: één set doet het werk en de volgende springt pas bij als die bijna op zijn maximum zit. Aan: alle sets delen het werk zodra er genoeg vraag is om elke set zijn minimaal vermogen te geven.\",\"more\":\"Voorbeeld met drie sets, elk met een minimaal vermogen van 50 W en een maximum van 800 W. Uit: bij 500 W levert één set alles; pas rond 680 W (85 % van 800 W) start de tweede, met een koude start (bij een 800 Plus ±17 s). Aan: vanaf 150 W werken alle drie (elk 50 W of meer), bij 120 W twee, onder 100 W één. Voordeel: een piek, zoals een waterkoker, wordt meteen opgevangen, zonder te wachten op een set die moet opstarten. Nadeel: de sets werken vaker op laag vermogen, met een lager rendement. Staat er ook een voorkeursset of Gelijk vermogen per set aan, dan wint deze optie: alle sets werken samen.\"},\"equal_power\":{\"label\":\"Gelijk vermogen per set\",\"help\":\"Elke werkende set krijgt hetzelfde vermogen, maar nooit meer dan zijn maximum: wat een set niet kwijt kan, gaat naar de andere.\",\"more\":\"Normaal volgt het aandeel de capaciteit en de SOC van elke set, zodat de sets gelijk blijven. Met gelijk vermogen krijgt elke set hetzelfde; ze lopen dan uit elkaar tot een van de sets zijn grens haalt. Voorbeeld: 2000 W leveren met een 800 Plus (max. 800 W) en een 1600 (max. 1600 W): gelijk zou 1000 + 1000 zijn, het wordt 800 + 1200. Zonder deze optie volgt het deel de capaciteit en de SOC (bij 1000 W en gelijke SOC ongeveer 330 W voor de 1,92 kWh en 670 W voor de 3,84 kWh).\"},\"switch_count_threshold\":{\"label\":\"Drempel voor schakelingen\",\"help\":\"In W: vanaf dit AC-vermogen telt de set als laden of leveren voor het aantal schakelingen.\",\"more\":\"Alleen voor de telling, niet voor de sturing. Een nieuwe stand telt pas als hij 10 s aanhoudt; terug naar rust telt niet. Met zonnepanelen op de set telt een beetje zon naar huis ook als leveren: verhoog de drempel als dat te vaak telt.\"},\"tariff_country\":{\"label\":\"Land\",\"help\":\"Het land waar je woont.\",\"more\":\"ZEPHYR toont alleen leveranciers van dit land. Leeg: het land van de gekozen leverancier, anders het land van Home Assistant (NL als dat geen NL of BE is).\"},\"tariff_region\":{\"label\":\"Gewest\",\"help\":\"Vlaanderen, Wallonië of Brussel.\",\"more\":\"In België verschillen nettarieven en heffingen per gewest. Alleen Vlaanderen heeft voorlopig een capaciteitstarief.\"},\"tariff_grid_area\":{\"label\":\"Netgebied\",\"help\":\"Het gebied van je netbeheerder.\",\"more\":\"Het netgebied bepaalt de nettarieven en in Vlaanderen het capaciteitstarief (€ per kW van je gemiddelde maandpiek).\"},\"peak_shaving\":{\"label\":\"Kwartierpiek afvlakken\",\"help\":\"Houdt je kwartierafname onder de doelpiek (capaciteitstarief).\",\"more\":\"Vlaanderen rekent het gemiddelde van je laatste 12 maandpieken; een maandpiek is je hoogste gemiddelde afname over één kwartier, minstens 2,5 kW. ZEPHYR telt het lopende kwartier en laat de accu meer leveren, of minder uit het net laden, zodra het kwartier boven het doel zou eindigen. Laden uit het net blijft altijd onder het doel. Alleen in Vlaanderen (België).\"},\"peak_target_kw\":{\"label\":\"Doelpiek\",\"help\":\"Leeg: de maandpiek tot nu.\",\"more\":\"Automatisch (leeg): de hoogste van 2,5 kW en de piek van deze maand tot nu. ZEPHYR voorkomt dan alleen een nieuwe, hogere maandpiek. Een vaste doelpiek (bijv. 3,5 kW) geldt de hele maand; lager dan 2,5 kW levert niets op.\"},\"peak_reserve_kwh\":{\"label\":\"Reserve voor pieken\",\"help\":\"Leeg: 2 kWh per set.\",\"more\":\"Alleen voor kwartierpieken: gewoon leveren stopt bij deze lading (bovenop het minimum en de buffer), alleen het afvlakken van een piek mag eruit leveren, tot het minimum. In Dynamic Forecasting laadt de planner de reserve bij op goedkope momenten; in Nul op de meter laadt ZEPHYR hem 's nachts (01:00–06:00) bij uit het net als de accu eronder zit, altijd onder de doelpiek; dat bijladen kijkt niet naar de prijs. Automatisch (leeg): 2 kWh per set, hoogstens 30 % van de bruikbare lading (teruggerekend op Vlaamse meetdata). 0 = geen reserve; de planner weegt een nieuwe maandpiek dan alleen in euro's af.\"},\"peak_month_entity\":{\"label\":\"Maandpiek van de meter\",\"help\":\"Optioneel: de piek van deze maand volgens de meter.\",\"more\":\"Een Belgische meter geeft de piek van deze maand (1-0:1.6.0); DSMR en HomeWizard tonen die als sensor. ZEPHYR gaat dan uit van de piek van de meter, ook na een herstart. Zonder sensor telt ZEPHYR de piek zelf.\"},\"preferred_set\":{\"label\":\"Voorkeursset\",\"help\":\"Deze set doet het werk als één set genoeg is: hij levert eerst en laadt eerst. Is hij leeg, vol of op zijn maximum, dan neemt de volgende het over. Geen = op SOC (leegste eerst laden, volste eerst leveren).\",\"more\":\"Boven het vermogen van de voorkeursset schakelt de volgende set binnen enkele seconden bij. De voorkeur gaat voor op het gemeten rendement. Een set die terugkomt nadat hij leeg of vol was of kalibreerde, neemt het pas over met wat marge, zodat er niet steeds gewisseld wordt (elke wissel is een start). Voorbeeld: 1600 AC+ (voorkeur) en 800 Plus, 's nachts 350 W: de 1600 levert alleen, tot hij op zijn minimum zit; daarna neemt de 800 Plus het over. Overdag 900 W zon: de 1600 laadt alleen; boven 1600 W schakelt de 800 Plus binnen enkele seconden bij.\"},\"price_all_in\":{\"label\":\"Deze bron is al all-in\",\"help\":\"Aan: de prijssensor bevat al btw, energiebelasting en opslag. ZEPHYR rekent hem terug naar de marktprijs en telt niets dubbel.\",\"more\":\"Alleen voor een Nord Pool- of ENTSO-E-sensor die al btw of opslag bevat. Beter is een kale sensor (btw 0, extra kosten 0). Met deze optie rekent ZEPHYR de prijs terug met de tarieventabel van je leverancier: de inkoopprijs is dan precies de sensorprijs. Wijkt de opslag in je sensor af van die van je leverancier, dan wijkt de terugleverprijs iets af. Niet voor de sensor van je leverancier zelf (Tibber, Zonneplan …): kies die bij Tarieven.\"},\"solar_shed_entities\":{\"label\":\"Zonnepanelen op de schuur\",\"help\":\"De omvormers waarvan de panelen op de schuur liggen; de rest ligt op het dak.\",\"more\":\"Kies dit per omvormer in de lijst Vermogen zonnepanelen: Dak of Schuur. Het huisplaatje toont het vermogen dan op de goede plek. Waar de panelen van de sets zelf staan, kies je bij Algemeen → Panelen van de sets.\"},\"curtail_below\":{\"label\":\"Afknijpen vanaf terugleverprijs\",\"help\":\"Knijp zonne-overschot ook af als terugleveren minder oplevert dan dit (all-in, in cent per kWh). 0 = alleen bij een negatieve prijs.\",\"more\":\"Bijvoorbeeld 1,0 ct: ZEPHYR knijpt af zodra terugleveren minder dan een cent per kWh oplevert; met een vaste vergoeding van een paar tienden van een cent dus altijd. De accu gaat eerst: ZEPHYR laat ruimte voor wat de sets nog kunnen laden en knijpt alleen af wat ze niet kunnen opnemen. Ook de eigen zonnepanelen van de sets leveren dan niet terug. De planner rekent afgeknepen zon onder deze prijs als niets waard.\"},\"curtail_switch_off\":{\"label\":\"Omvormers mogen uit\",\"help\":\"Is er bij een negatieve prijs (of onder de drempel) nog overschot terwijl de omvormers op hun laagste stand staan, dan zet ZEPHYR ze één voor één uit (met hun schakelaar, als je die gekozen hebt), de grootste als laatste. Na het weer aanzetten duurt het een paar minuten voordat een omvormer weer levert.\",\"more\":\"Of je 1 of 4 omvormers hebt maakt niet uit: dit is één knop voor allemaal. Minimaal 5 minuten tussen twee wissels per omvormer.\"},\"ha_notifications\":{\"label\":\"Meldingen in Home Assistant\",\"help\":\"Aan: ZEPHYR zet een melding in HA. Uit: alleen in ZEPHYR.\",\"more\":\"Dit gaat over de meldingen van ZEPHYR in de meldingenlijst van HA. Reparaties (Instellingen → Systeem → Reparaties) blijven altijd: daar moet je iets aan doen. In het paneel blijft alles zichtbaar.\"},\"ui_language\":{\"label\":\"Taal\",\"help\":\"De taal in ZEPHYR.\",\"more\":\"Net zoals Home Assistant volgt ZEPHYR de taal van je HA-profiel. Namen van entiteiten, de opties onder Configureren en reparaties vertaalt Home Assistant zelf; die volgen altijd de taal van je profiel. Datum- en getalnotatie blijven die van Home Assistant.\"},\"house_temperature\":{\"label\":\"Huis op buitentemperatuur\",\"help\":\"ZEPHYR leert uit het huisverbruik hoeveel meer het huis op een koude (of warme) dag gebruikt. Voor een warmtepomp zonder eigen meter.\",\"more\":\"Voor een warmtepomp of elektrische verwarming zonder eigen energieteller. ZEPHYR vergelijkt het huisverbruik per dag (zonder de verbruikers die het al apart telt) met de graaddagen van de buitentemperatuur. Alleen als er een duidelijk verband is (minstens 10 dagen, genoeg verschil in temperatuur) past ZEPHYR het plan aan met de weersverwachting: morgen kouder dan deze week betekent meer verbruik. Hij gebruikt dezelfde weerentiteit als bij Verbruikers. Heeft de warmtepomp een eigen energieteller? Gebruik dan *Op buitentemperatuur* bij die verbruiker: dat is preciezer.\"},\"house_heating_limit_c\":{\"label\":\"Stookgrens van het huis\",\"help\":\"Onder deze buitentemperatuur stookt het huis.\",\"more\":\"Standaard 16 °C. De graaddagen tellen vanaf hier: bij 6 °C heeft een dag 10 graaddagen.\"},\"house_cooling_limit_c\":{\"label\":\"Koelgrens van het huis\",\"help\":\"Boven deze buitentemperatuur koelt het huis.\",\"more\":\"Standaard 22 °C. De koelgraaddagen tellen vanaf hier.\"},\"ac_pv_outlet\":{\"label\":\"Proef: AC-zon doorlaten (Mix, of omvormer op het off-grid stopcontact)\",\"help\":\"SolarFlow Mix met een omvormer op de PV-IN AC-poort: nooit stil op 0 W als er zon verwacht wordt (hij laadt dan 150 W, zodat de zon de accu in kan), en bij een volle accu gaat de zon door naar huis en net. Een set met een omvormer op het off-grid stopcontact (2400 AC+): bij een volle accu gaat die zon door naar huis en net.\",\"more\":\"Gemeten: een Mix met beide limieten op 0 W laat geen zon van zijn AC-poort door, en bij een volle accu begrenst hij zijn eigen zon op wat hij levert. Met deze proef laadt een stilstaande Mix 150 W zolang het plan zon verwacht; blijft de AC-zon dan 2 minuten onder 50 W, dan kwam dat uit het net en wacht de proef 15 minuten. Bij een volle accu levert de Mix minstens de AC-zon van de laatste minuten (niet bij een negatieve prijs met afknijpen aan). Alles wat hij doet staat in het logboek. Een 2400 AC+ met een omvormer op het off-grid stopcontact laadt die zon zelf; met deze proef levert hij bij een volle accu minstens wat die omvormer de laatste minuten gaf (en 150 W om hem op gang te helpen), zodat de zon niet verloren gaat.\"},\"planner_rte\":{\"label\":\"Rendement heen en terug\",\"help\":\"Leeg: gemeten door ZEPHYR.\",\"more\":\"Wat van een kWh die de accu in gaat er weer uit komt (laden × leveren). Ingevuld rekent de planner altijd hiermee, gelijk verdeeld over laden en leveren. Leeg: per set uit de meter van de set, anders gemeten aan de set zelf over zijn SOC (minstens een week), anders voorzichtig 85 %. Wat de sets zelf per vermogen melden, overschat het rendement en telt niet.\"},\"exp_payback\":{\"label\":\"Terugverdientijd tonen\",\"help\":\"Toont op Besparing hoe lang het duurt voor de accu terugverdiend is.\",\"more\":\"Experimenteel: de prognose rust eerst op je teruglevering van het afgelopen jaar en na 60 dagen op de gemeten besparing.\"},\"battery_purchase_eur\":{\"label\":\"Aanschafprijs accu\",\"help\":\"Wat de accu kostte, inclusief btw.\",\"more\":\"Zonder aanschafprijs toont ZEPHYR geen terugverdientijd.\"},\"battery_start_date\":{\"label\":\"Startdatum\",\"help\":\"Wanneer de accu in gebruik kwam. Leeg: de eerste dag in het kostenlogboek.\",\"more\":\"Vul hem in als de accu al voor ZEPHYR in gebruik was.\"},\"solar_correction\":{\"label\":\"Zonneverwachting corrigeren\",\"help\":\"Plan met ZEPHYR's correctie van de verwachting, geleerd uit je eigen opwek.\",\"more\":\"ZEPHYR leert het meeste dat je panelen ooit per uur en week gaven (schaduw, oriëntatie, een omvormer die aftopt) en hoeveel de verwachting per maand en uur afweek, uit de statistiek van Home Assistant en zijn eigen gegevens. Daarmee kapt en corrigeert hij de verwachting; het weer zelf voorspelt hij niet beter. Diagnose toont de verwachting en de correctie naast elkaar, ook als dit uit staat.\"},\"solar_caution\":{\"label\":\"Voorzichtige zonneverwachting\",\"help\":\"Plan met minder zon dan verwacht, zodat de accu 's nachts niet te leeg blijft.\",\"more\":\"ZEPHYR plant met zon een deel van de weg van de verwachting naar de ondergrens (10 %): licht 30 %, voorzichtig 60 %. Valt de zon tegen, dan is er 's nachts genoeg geladen; valt hij mee, dan gaat het extra in de accu of naar het net. Alleen met een bron die een ondergrens geeft, zoals Solcast; zonder verandert er niets. Staat de correctie van de zonneverwachting aan, dan komt de voorzichtige stap daarna.\"}},\"restarting\":\"ZEPHYR start opnieuw met de nieuwe instellingen…\",\"pending\":\"{n} wijzigingen nog niet opgeslagen · ZEPHYR start kort opnieuw\",\"pending_one\":\"1 wijziging nog niet opgeslagen · ZEPHYR start kort opnieuw\",\"cancel\":\"Annuleren\",\"save_restart\":\"Opslaan en herstarten\",\"saving\":\"Bezig…\",\"saved\":\"opgeslagen\",\"not_saved\":\"niet opgeslagen\",\"reset\":\"Standaard terugzetten\",\"clear\":\"Leegmaken\",\"remove\":\"Weghalen\",\"choose_entity\":\"Kies of typ een entiteit\",\"actions\":{\"heating\":\"draait\",\"cooling\":\"draait\",\"drying\":\"draait\",\"fan\":\"draait\",\"preheating\":\"draait\",\"defrosting\":\"ontdooit\",\"idle\":\"staat stil\",\"off\":\"uit\"},\"errors\":{\"out_of_range\":\"Buiten de grenzen.\",\"off_step\":\"Past niet bij de stapgrootte.\",\"draft_refused\":\"Niet opgeslagen. {fields}\",\"not_a_number\":\"Geen getal.\",\"not_a_bool\":\"Ongeldige waarde.\",\"not_a_date\":\"Ongeldige datum.\",\"required\":\"Mag niet leeg zijn.\",\"unknown_choice\":\"Onbekende keuze.\",\"choose_one\":\"Kies minstens één.\",\"below_model_floor\":\"Lager dan dit model stabiel haalt.\",\"not_an_entity\":\"Dit soort entiteit past hier niet.\",\"entity_missing\":\"Entiteit niet gevonden.\",\"unknown_key\":\"Onbekende instelling.\",\"p1_missing\":\"Kies een netmeter.\",\"p1_pair_incomplete\":\"Kies zowel de afname- als de terugleversensor.\",\"p1_pair_same\":\"Afname en teruglevering moeten twee verschillende sensoren zijn.\",\"excluded_needs_counter\":\"De klimaatentiteit werkt alleen samen met de energieteller van de airco. Kies de teller of maak de klimaatentiteit leeg.\",\"failed\":\"Opslaan lukte niet. Probeer het opnieuw.\",\"range\":\"Kies een waarde van {min} tot en met {max}{unit}.\",\"entity_domain\":\"Dit veld verwacht een {domain}-entiteit.\",\"wrong_country\":\"Deze leverancier hoort niet bij het gekozen land.\",\"wrong_region\":\"Dit netgebied hoort niet bij het gekozen gewest.\",\"supplier_all_in\":\"Dit is de all-in prijs van je leverancier. ZEPHYR heeft de kale marktprijs nodig (Nord Pool, ENTSO-E of EnergyZero) en rekent de prijs van je leverancier zelf uit. Kies een marktbron en bij Tarieven je leverancier.\",\"supplier_no_price\":\"Deze integratie van je leverancier heeft geen sensor met de stroomprijs van nu (in €/kWh). Kies een marktbron (Nord Pool, ENTSO-E of EnergyZero) en bij Tarieven je leverancier.\",\"nordpool_not_loaded\":\"Nord Pool van HA zelf is niet geladen, dus deze sensor geeft geen prijzen. Meestal komt dat doordat de Nord Pool-integratie uit HACS (dezelfde naam) hem vervangt. Kies die HACS-sensor, ingesteld zonder btw en opslag, of verwijder de HACS-versie, herstart HA en voeg Nord Pool opnieuw toe.\"},\"vac_active\":\"Op vakantie\",\"vac_home\":\"Thuis\",\"vac_off\":\"De planner rekent met het gewone verbruik.\",\"vac_until\":\"Tot {until}. De planner rekent tot dan met het verbruik bij afwezigheid en laadt op tijd voor de terugkomst.\",\"vac_open\":\"Zonder einddatum; zet het uit als je terug bent.\",\"vac_auto\":\"Vanzelf aan sinds {since}: niemand is 24 uur thuis geweest (optie hieronder). Gaat uit zodra iemand thuiskomt.\",\"vac_until_label\":\"Terug op\",\"vac_start\":\"Vakantie aanzetten\",\"vac_stop\":\"Vakantie uitzetten\",\"vac_help\":\"Tijdens een vakantie rekent de planner met het sluimerverbruik en leert hij dat apart; het gewone verbruiksprofiel blijft schoon. Een einddatum is optioneel.\",\"house_note\":\"Wanneer je je apparaten meestal laat draaien. Met één tik onder Prijzen en plan kiest ZEPHYR de goedkoopste start binnen dit venster. Als je het venster wijzigt, start ZEPHYR kort opnieuw.\",\"house_floor_scheme\":\"alleen bij het huisplaatje; wordt wel onthouden\",\"house_floor\":\"Verdieping\",\"save\":\"Opslaan\",\"discard\":\"Annuleren\",\"floors\":{\"attic\":\"Zolder\",\"first\":\"1e verdieping\",\"ground\":\"Begane grond\",\"shed\":\"Schuur\",\"outside\":\"Buiten\",\"basement\":\"Kelder\"},\"appl_learned\":\"geleerd uit {n} programma's\",\"appl_default\":\"standaardprofiel\",\"appl_airco\":\"niet uit de accu (Grote verbruikers)\",\"appl_from\":\"Niet vóór\",\"appl_until\":\"Klaar om\",\"appl_parts\":\"Dagdelen\",\"parts\":{\"morning\":\"Ochtend\",\"afternoon\":\"Middag\",\"evening\":\"Avond\",\"night\":\"Nacht\"},\"part_hours\":{\"morning\":\"6–12 uur\",\"afternoon\":\"12–18 uur\",\"evening\":\"18–24 uur\",\"night\":\"0–6 uur\"},\"appl_shown\":\"Tonen op Stroom\",\"appl_after\":\"Altijd na de was\",\"appl_after_help\":\"plan de droger mee (één keer, na de laatste was) als je de was plant\",\"sections\":{\"meter\":\"Meter\",\"prices\":\"Prijzen\",\"solar\":\"Zon\",\"counters\":\"Tellers\",\"plan\":\"Plan\",\"curtail\":\"Afknijpen\",\"solar_charge\":\"Laden uit zon\"},\"group_sub\":{\"battery\":\"sets, min., max., kalibratie\",\"tariffs\":\"leverancier, opslagen, vaste kosten\",\"corrections\":\"warmtepomp, airco, laadpaal, Quooker\",\"vacation\":\"niemand thuis\",\"house\":\"apparaten, verdieping\",\"testing\":\"live na herstart\",\"about\":\"versie, steunen\",\"general\":\"taal, meldingen, huis\",\"consumers\":\"apparaten, airco, laadpaal, boiler\",\"experimental\":\"nog niet af\"},\"sets_one\":\"Set\",\"sets_many\":\"Sets\",\"sets_sub\":\"naam en fase\",\"sets_unknown\":\"Fase onbekend bij {sets}: ZEPHYR rekent dan met het slechtste geval.\",\"phase_box\":\"Vermogen per fase\",\"phase_box_sub\":\"optioneel · voor de diagnose en het herkennen van de fase per set\",\"phase_import\":\"Afname\",\"phase_export\":\"Teruglevering\",\"phase_power\":\"Vermogen\",\"table_from\":\"uit de tabel\",\"table_own\":\"eigen bedrag\",\"table_source\":\"bron: {source}\",\"table_checked\":\"gecontroleerd {date}\",\"table_published\":\"gepubliceerd {value} incl. btw\",\"table_value\":\"tabel: {value}\",\"table_unpublished\":\"Niet gepubliceerd door {supplier}\",\"table_missing_export\":\"Vul je opslag teruglevering in (de verkoopvergoeding, op je contractbevestiging of jaarafrekening). Tot dan rekent ZEPHYR teruglevering met de kale marktprijs.\",\"table_missing_certificates\":\"Vul de bijdrage groene stroom en WKK in. {supplier} vermeldt die op de tariefkaart, meestal rond 1,5 ct/kWh. Tot je die invult, is je afnameprijs iets te laag.\",\"table_missing_fee\":\"{supplier} publiceert geen vaste vergoeding in de tabel: de vaste kosten per maand tellen alleen databeheer. Vul Vaste kosten per maand in.\",\"target_box\":\"Doel op het net\",\"target_box_sub\":\"Waar de accu op mikt. + = afname, − = teruglevering.\",\"target_dir\":{\"import\":\"{w} W afname\",\"export\":\"{w} W teruglevering\",\"zero\":\"0 W\"},\"target_crossed\":\"Het doel bij laden ligt boven dat bij leveren. Dat werkt, maar de accu kan vaker tussen laden en leveren wisselen.\",\"target_more\":{\"t1\":\"Standaard: leveren +5 W, laden −30 W. Dat geeft de minste afname en teruglevering.\",\"t2\":\"Sommige meters doen het niet goed als ze vaak tussen afname en teruglevering wisselen. Kies dan voor beide een positief getal (bijv. +25 W). De meter blijft dan aan de afnamekant. Dat kost wat extra afname: bij +25 W ongeveer 0,025 kWh per uur dat de accu levert of laadt.\",\"t3\":\"Doel bij laden boven 0: de accu laadt dan voor dat aantal watt uit het net.\",\"t4\":\"Per seizoen wisselen kan met een HA-automatisering op de entiteiten Doelwaarde net bij leveren en Doelwaarde net bij laden.\",\"t5\":\"Bij een negatieve terugleverprijs levert ZEPHYR nooit terug, ook niet als het doel bij leveren negatief is.\"},\"target_slow\":\"Je meter meldt elke {s} s (DSMR 4 of ouder): sommige van die meters wisselen slecht tussen afname en teruglevering.\",\"target_fast\":\"Je meter is snel genoeg; je kunt dit terugzetten naar de standaard.\",\"section_sub\":{\"solar_charge\":\"ZEPHYR laadt pas uit de zon als het overschot een tijdje groot genoeg is, en stopt pas als je een tijdje stroom afneemt. Zo schakelt de accu minder vaak aan en uit: Dat spaart het relais, en bij een klein overschot levert laden toch weinig op.\"},\"solar_below_min\":\"Onder het minimaal vermogen ({w} W) start de accu toch pas bij het minimum.\",\"auto\":\"automatisch\",\"auto_sets\":\"Automatisch: {w} ({build}, zoals de sets melden).\",\"auto_set\":\"Automatisch: {w}, zoals de set meldt.\",\"auto_own\":\"Eigen maximum; automatisch zou {w} zijn.\",\"auto_above\":\"Hoger dan de sets toestaan; ZEPHYR gebruikt {w}.\",\"auto_fuse_1\":\"Automatisch: {a} A, de gangbare zekering bij 1 fase.\",\"auto_fuse_3\":\"Automatisch: {a} A per fase, de gangbare zekering bij 3 fasen.\",\"grid_import_tip\":\"Aanbevolen met een laadpaal of warmtepomp.\",\"fixed_note\":\"Vast of variabel contract: vul de bedragen per kWh van je tariefkaart in, inclusief btw. Energiebelasting en btw komen uit de tarieventabel; de marktprijs telt niet mee.\",\"appl_base_load\":\"Dit apparaat draait altijd; het zit al in het basisverbruik.\",\"switched_own\":\"Overgezet naar Eigen tarieven: de bedragen van {supplier} staan erin, met jouw aanpassing. Pas aan wat je wilt; Annuleren zet het terug.\",\"supplier_note_kept\":\"Met een leverancier gelden de bedragen uit de tarieventabel ({source}). Vul je zelf een bedrag in, dan ga je over naar Eigen tarieven; je eigen bedragen worden daar onthouden.\",\"p1_on_change\":\"Je netmeter meldt alleen als de waarde verandert. ZEPHYR werkt daar omheen, maar een sensor die elk telegram meldt, is beter. Bij de DSMR-integratie zijn dat vaak de vermogenssensoren voor afname en teruglevering (Power consumption en Power production).\",\"auto_group_fuse\":\"Automatisch: {a} A (meer dan één set).\",\"src_loading\":\"Prijsbronnen zoeken…\",\"src_recommended\":\"Aanbevolen\",\"src_quarter\":\"per kwartier\",\"src_hour\":\"per uur\",\"src_other\":\"Andere sensor…\",\"src_hour_tip\":\"Zet de integratie op per kwartier als dat kan.\",\"src_not_bare\":\"De gekozen prijssensor is niet kaal ({label}): ZEPHYR telt opslag, belasting en btw zelf op.\",\"src_use\":\"Gebruik {name}\",\"src\":{\"bare\":\"kale prijs\",\"vat\":\"met btw\",\"markup\":\"met opslag of belasting\",\"cents\":\"in centen\",\"different\":\"wijkt af van EnergyZero\",\"unknown\":\"nog niet te controleren\",\"not_supported_yet\":\"nog niet ondersteund\",\"supplier_all_in\":\"prijs van de leverancier, all-in\",\"supplier_no_price\":\"leverancier zonder prijssensor\",\"currency\":\"geen euro\",\"converts_vat\":\"ZEPHYR haalt de btw eraf\",\"converts_cents\":\"ZEPHYR rekent centen om\",\"nordpool_not_loaded\":\"Nord Pool van HA niet geladen\"},\"src_change\":\"Andere bron kiezen ({n} gevonden)\",\"grid_area_region_first\":\"Kies eerst het gewest.\",\"grid_area_pick\":\"Kies je netgebied\",\"supplier_search\":\"Zoek of kies een leverancier\",\"supplier_popular\":\"Bekend\",\"supplier_all\":\"Alle leveranciers (A–Z) · {n}\",\"supplier_none\":\"Geen leverancier gevonden.\",\"contract_kind\":{\"dynamic\":\"dynamisch\",\"fixed\":\"vast\",\"variable\":\"variabel\"},\"capacity_tariff\":\"Capaciteitstarief: € {eur} per kW per jaar, minstens {min} kW.\",\"capacity_tariff_excl\":\"Capaciteitstarief: € {eur} per kW per jaar zonder btw, minstens {min} kW.\",\"supplier_unsupported\":\"Voor een vast of variabel contract in België rekent ZEPHYR nog niet. Kies een dynamische leverancier of Eigen tarieven.\",\"supplier_values_missing\":\"De tarieventabel heeft nog geen bedragen voor deze leverancier. Kies voorlopig Eigen tarieven.\",\"grid_area_needed\":\"Kies je netgebied: zonder netgebied rekent ZEPHYR geen Belgische prijzen.\",\"own_value\":\"Eigen waarde\",\"back_table\":\"terug naar de tabel ({value})\",\"back_auto\":\"terug naar automatisch ({value})\",\"back_default\":\"terug naar de standaard ({value})\",\"preferred_none\":\"Geen (op SOC)\",\"preferred_overruled\":\"Aan: dit gaat voor op de voorkeursset.\",\"src_replaced\":\"Je prijsbron was de all-in prijs van je leverancier ({from}). Die telt belasting dubbel en heeft geen prijzen vooruit; ZEPHYR gebruikt nu {to}.\",\"src_replaced_none\":\"De all-in prijs van je leverancier ({from}) is geen bron, en ZEPHYR vond geen marktprijs. Kies Nord Pool, ENTSO-E of EnergyZero; tot dan maakt ZEPHYR geen plan.\",\"src_choose_other\":\"Andere bron kiezen\",\"src_bare_how\":\"Zo maak je een kale sensor\",\"src_bare_steps\":\"Nord Pool (Marketplace): voeg de integratie nog een keer toe, of open de opties, en zet btw op 0 en extra kosten (additional costs) op {{ 0.0 }}. ENTSO-E: btw 0 en geen prijssjabloon. Kies daarna die nieuwe sensor hier.\",\"src_or_all_in\":\"Of zet hieronder Deze bron is al all-in aan: dan rekent ZEPHYR de prijs terug en telt niets dubbel.\",\"solar_where\":\"Waar liggen deze panelen?\",\"solar_where_roof\":\"Dak\",\"solar_where_shed\":\"Schuur\",\"inverters\":{\"title\":\"Zonnepanelen en omvormers\",\"how\":\"Bij een negatieve terugleverprijs, of onder de drempel hieronder, regelt de grootste omvormer met een begrenzing fijn bij. Is dat niet genoeg en mogen omvormers uit, dan gaan de andere uit, de kleinste eerst. Zodra de prijs weer boven de drempel is, zet ZEPHYR alles terug.\",\"count_set\":\"{n} set\",\"count_sets\":\"{n} sets\",\"count_one\":\"1 omvormer\",\"count\":\"{n} omvormers\",\"set\":\"Zendure-set\",\"set_panels\":\"{set} (eigen panelen)\",\"set_hint\":\"ZEPHYR regelt dit zelf via de set: de panelen laden de accu en voeden het huis, niets gaat naar het net. Hier hoef je niets in te stellen.\",\"roles\":{\"regulator\":\"regelt fijn\",\"unit\":\"gaat uit als nodig\",\"export_limit\":\"blokkeert teruglevering\",\"set\":\"levert niet terug\"},\"name\":\"Naam\",\"name_n\":\"Omvormer {n}\",\"kind\":\"Soort\",\"kinds\":{\"limit\":\"Begrenzing (%)\",\"switch\":\"Aan/uit\",\"export_limit\":\"Exportbegrenzer\"},\"entity\":\"Entiteit\",\"kind_hint\":{\"limit\":\"Getal-entiteit in %, bijv. Active power limit van SolarEdge.\",\"switch\":\"Schakelaar: aan = levert, uit = afgeknepen.\",\"export_limit\":\"Schakelaar: aan = niet terugleveren. Een eerder ingestelde schakelaar staat hier.\"},\"rated\":\"Nominaal vermogen\",\"rated_optional\":\"optioneel\",\"add\":\"Omvormer toevoegen\",\"errors\":{\"required\":\"Verplicht.\",\"not_number\":\"Kies een getal-entiteit (number.…).\",\"not_switch\":\"Kies een schakelaar (switch.…).\",\"not_found\":\"Deze entiteit bestaat niet in HA.\",\"bad_number\":\"Vul een vermogen in W in.\",\"bad_min\":\"Vul 0 tot 2.000 W in.\"},\"switch\":\"Aan/uit-schakelaar (optioneel)\",\"switch_hint\":\"Levert je omvormer op 0 % nog vermogen? Kies dan ook de schakelaar. ZEPHYR begrenst eerst, en zet hem pas uit als er onder de drempel nog overschot is.\",\"min\":\"Vermogen op 0 %\",\"min_hint\":\"Wat de omvormer op 0 % nog levert, bijvoorbeeld 190 W. ZEPHYR zet hem pas weer aan als je huis meer dan dit van het net haalt, zodat hij niet steeds aan en uit gaat.\",\"pending\":\"Omvormers gewijzigd, nog niet opgeslagen\"},\"appl_name\":\"Naam\",\"appl_name_hint\":\"Nog zonder eigen naam ({id}). Pas aan en sla op.\",\"appl_name_empty\":\"Geef een naam.\",\"appl_name_long\":\"Maximaal 40 tekens.\",\"appl_name_taken\":\"Deze naam is al in gebruik.\",\"appl_which\":\"Apparaten zijn programma's die ZEPHYR op het goedkoopste moment plant: vaatwasser, wasmachine, droger. Iets dat apart voorspeld wordt of niet uit de accu mag (airco, warmtepomp, laadpaal, Quooker) hoort bij Grote verbruikers. Zet een stekker bij één van de twee.\",\"appl_add\":\"Apparaat toevoegen\",\"appl_remove\":\"Verwijderen\",\"appl_remove_ask\":\"Verwijderen? De geleerde programma's gaan verloren.\",\"fc_hours\":\"kijkt {h} uur vooruit\",\"fc_error\":\"ophalen mislukt\",\"fc_not_installed\":\"niet geïnstalleerd (Marketplace)\",\"fc_best\":\"beste\",\"fc_error_mean\":\"gem. fout € {e}\",\"fc_off\":\"Uit\",\"fc_epex_note\":\"Gratis publieke voorspelling, geen garantie. ZEPHYR vraagt hem elke 6 uur op als EpexPredictor meten aan staat of als je hem kiest.\",\"fc_none_found\":\"Installeer ha-jeroen-nl (met eigen API-sleutel) of DynTarNL uit de Marketplace.\",\"fc_current_unusable\":\"Nu ingesteld: {entity} (niet bruikbaar: geen voorspelling). Kies hieronder een bron.\",\"fc_pending\":\"wordt opgehaald…\",\"fc_epex_off\":\"niet opgevraagd (zet EpexPredictor meten aan of kies hem)\",\"fc_no_forecast\":\"geen voorspelling, alleen bekende prijzen\",\"about\":{\"changelog\":\"Wat is er nieuw\",\"issue\":\"Probleem melden\",\"support\":\"ZEPHYR steunen\",\"support_text\":\"ZEPHYR is gratis en open source, en wordt in de vrije tijd gemaakt. Heb je er wat aan, dan kun je de ontwikkeling steunen met een kleine donatie. Het is niet verplicht: ZEPHYR blijft gratis.\",\"donate\":\"Doneren via Ko-fi\",\"scan\":\"Of scan met je telefoon\"},\"breaker_also\":\"Ook op deze automaat:\",\"breaker_needs_fuse\":\"Vul de groep van de sets in, anders doet dit niets.\",\"table_missing_import\":\"{supplier} publiceert de opslag op de inkoop niet (alleen in de app of op de factuur). Vul hem hier in, zonder btw. Tot dan rekent ZEPHYR zonder opslag: je inkoopprijs is ±1–3 ct te laag.\",\"table_missing_other\":\"Niet gepubliceerd door {supplier}; vul het bedrag in.\",\"supplier_note_missing\":\"{supplier} publiceert niet alles: vul de velden met een waarschuwing zelf in. Je leverancier blijft {supplier}.\",\"table_missing_import_top\":\"De opslag op de inkoop ontbreekt: {supplier} publiceert die niet. Vul hem in bij Inkoopvergoeding; tot dan zijn je inkoopprijzen ±1–3 ct te laag.\",\"bonus_no_export\":\"ZEPHYR levert binnen het tijdvak ({window} deze maand) niet uit de accu terug aan het net, om je zonnebonus niet in gevaar te brengen. Leveren aan je eigen huis blijft gewoon.\",\"house_temp_own_line\":\"Je warmtepomp heeft al een eigen lijn; die telt hier niet dubbel mee.\",\"house_temp_own_line_other\":\"Een verbruiker met Op buitentemperatuur heeft al een eigen lijn; die telt hier niet dubbel mee.\",\"bonus_use\":\"Zonnebonus {period}: {used} van {cap}.\",\"bonus_full\":\"Zonnebonus {period}: de grens van {cap} is bereikt; ZEPHYR rekent zonder bonus.\",\"bonus_calendar_year\":\"dit kalenderjaar\",\"bonus_contract_year\":\"dit contractjaar\",\"bonus_household\":\"{supplier} geeft geen zonnebonus aan huishoudens met een thuisbatterij. ZEPHYR rekent daarom zonder bonus.\",\"solar_from_sets\":\"Nu telt alleen de zon van de sets. Heb je ook een omvormer met panelen, kies dan hier zijn teller; de zon van de sets blijft meetellen.\",\"min_below_floor\":\"Lager dan de set kan; ZEPHYR gebruikt {w}.\",\"tariff_option_source\":\"Bron\",\"tariff_option_checked\":\"gecontroleerd {date}\",\"tariff_option_failed\":\"Opslaan lukte niet; probeer het opnieuw.\",\"experimental\":{\"intro\":\"Hier staan functies om uit te proberen voordat ze af zijn. Ze kunnen veranderen of weer verdwijnen.\",\"hide\":\"Experimenteel verbergen\",\"none\":\"Er is nu niets om uit te proberen.\"},\"theme\":{\"label\":\"Thema\",\"help\":\"Automatisch volgt Home Assistant. Licht of Donker geldt alleen voor deze browser.\",\"auto\":\"Automatisch\",\"light\":\"Licht\",\"dark\":\"Donker\"},\"src_why_grey\":\"Niet te kiezen ({label}): ZEPHYR wil de kale marktprijs en telt opslag, belasting en btw zelf op.\",\"src_none_bare\":\"Geen kale prijsbron gevonden. De Nord Pool-integratie die in Home Assistant zelf zit, geeft altijd de kale prijs: Instellingen → Apparaten & diensten → Integratie toevoegen → Nord Pool.\",\"plan72\":{\"label\":\"72 uur in Prijzen en plan\",\"help\":\"Een knop 72 uur met vandaag, morgen en overmorgen. Overmorgen is een verwachting (gestreept). Geldt voor deze browser en meteen, zonder opslaan.\"},\"sf_prev_title\":\"Wat de correctie verandert\",\"sf_prev_learning\":\"ZEPHYR leert nog; na een nacht staat hier wat de correctie zou veranderen.\",\"sf_prev_today\":\"Vandaag: verwachting → gecorrigeerd\",\"sf_prev_error\":\"Gemiddelde fout per dag, laatste {n} dagen\",\"sf_prev_on\":\"Staat aan: de planner rekent met het gecorrigeerde getal.\",\"sf_prev_off\":\"Staat uit: de planner rekent met de verwachting zelf; dit is ter vergelijking.\",\"sf_prev_more\":\"Per dag in Diagnose\",\"be\":{\"contract\":\"Eigen contract (België)\",\"contract_sub\":\"Alle bedragen zonder btw, zoals op je tariefkaart (een prijs met 6 % btw deel je door 1,06). Leeg: de waarde uit de tarieventabel.\",\"energy_price\":{\"label\":\"Energieprijs per kWh\",\"help\":\"Je vaste prijs per kWh, zonder btw, zoals op je tariefkaart.\",\"more\":\"Met een vaste prijs voor verbruik rekent ZEPHYR zonder Belpex voor afname. Vul hier je energieprijs per kWh in, zonder btw (een prijs met 6 % btw deel je door 1,06). Netkosten, heffingen en het capaciteitstarief komen uit de tarieventabel van je netgebied.\"},\"injection_margin\":{\"label\":\"Opslag injectie\",\"help\":\"Bij Belpex opgeteld (een inhouding is negatief), zonder btw. Leeg: de tabel.\",\"more\":\"Je injectieprijs is factor × Belpex + deze opslag. Houdt je leverancier iets in, vul het negatief in, bijvoorbeeld −0,012. Krijg je een vaste injectieprijs, zet dan de factor voor injectie op 0 en vul de prijs hier in. Leeg: de waarde uit de tabel.\"},\"factor_export_fixed_help\":\"De factor op Belpex in je injectieformule, bijvoorbeeld 0,95. Leeg: 1,0.\"},\"raise_own_one\":\"{set} heeft zelf een laadgrens van {w}, bijvoorbeeld van HEMS of een andere regelaar.\",\"raise_own_many\":\"Een of meer sets hebben zelf een lagere laadgrens, bijvoorbeeld van HEMS of een andere regelaar.\",\"vac_cal_next\":\"Volgende vakantie in de agenda\",\"vac_cal_now\":\"Vakantie in de agenda, nu\",\"vac_cal_until\":\"tot {until}\",\"vac_cal_more\":\"+ {n} later\",\"vac_cal_none\":\"Geen vakantie in de agenda in de komende 30 dagen.\",\"sell_view\":{\"label\":\"Terugleverprijs in de prijsgrafiek\",\"help\":\"Als vaag onderste deel van elke staaf (het deel erboven in volle kleur is het verschil met de inkoopprijs), als lijn, of niet. Geldt voor deze browser; de prijzenkaart heeft een eigen optie.\"},\"cents_unit\":\"ct per kWh\",\"curtail_now\":{\"curtailed\":\"Nu: {price} → afgeknepen\",\"below\":\"Nu: {price} → onder de drempel; de accu laadt eerst, de rest wordt afgeknepen\",\"above\":\"Nu: {price} → niet afgeknepen\",\"no_inverter\":\"Zonder omvormer in de lijst geldt de drempel alleen voor de eigen panelen van de sets: die leveren dan niet terug.\"}}"),
		airco: {
			blocked: "{name} {kw} · niet uit de accu",
			kept_off: "({kw} nu buiten de accu)",
			allowed: "Airco {mode} · mag uit de accu",
			estimate: "schatting",
			estimate_more: "Geschat uit de energieteller van de airco (stappen van {kwh} kWh). Tussen twee stappen zakt de schatting vanzelf; stoppen ziet ZEPHYR direct aan de klimaatentiteit.",
			blocked_many: "{who} {kw} · niet uit de accu",
			blocked_many_unknown: "{who} · niet uit de accu",
			blocked_on: "{name} aan · niet uit de accu",
			on_pending: "aan · schatting volgt",
			on: "aan",
			pending: "schatting volgt",
			pending_more: "Vermogen volgt bij de eerste stap van de energieteller (meestal binnen 15 minuten na een herstart)."
		},
		control: {
			mode: "Modus",
			live_title: "Live sturen aanzetten",
			live_text: "ZEPHYR gaat de accu echt sturen. Uitzetten kan altijd met dezelfde knop.",
			live_blocked: "Live sturen kan nu niet:",
			live_start: "Live sturen",
			cancel: "Annuleren",
			failed: "Lukte niet: {error}",
			close: "Sluiten",
			blocker: {
				no_p1: "Geen netmeter gekozen.",
				p1_silent: "De netmeter meldt niets.",
				no_sets: "Geen sets gevonden.",
				offline: "{set} is offline.",
				serial: "{set} meldt een ander serienummer.",
				fault: "{set} meldt een fout.",
				test: "Er loopt een schrijftest.",
				foreign: "{set} wordt nog door een ander systeem gestuurd. Zet dat eerst uit; live sturen kan 5 minuten nadat dat systeem stopte.",
				elsewhere: "{set} zit ook in {integration}. Haal de set daar weg of zet die integratie uit; daarna kan live. Bij de Zendure-integratie (zendure_ha) kan het ook zo: zet daar Operation op Uit, dan leest die integratie alleen mee."
			},
			shadow_title: "Naar schaduw?",
			shadow_text: "ZEPHYR stopt met sturen; de sets houden hun laatste stand. ZEPHYR blijft wel meten en plannen.",
			shadow_start: "Naar schaduw"
		},
		diag: /* @__PURE__ */ JSON.parse("{\"title\":\"Diagnose\",\"intro\":\"Voor een melding op GitHub of hulp op het forum: download de diagnose. Serienummers en IP-adressen worden weggelaten; namen van je entiteiten staan er wel in.\",\"download\":\"Diagnose downloaden\",\"export\":\"Kostenlogboek downloaden\",\"busy\":\"Bezig…\",\"exported\":\"{path} gedownload ({rows} kwartieren).\",\"failed\":\"Lukte niet: {error}\",\"counters\":\"Schrijfacties, laatste 24 uur\",\"set\":\"Set\",\"ram\":\"Vermogen\",\"flash\":\"Flash\",\"relay\":\"Relais (gestuurd)\",\"failed_col\":\"Mislukt\",\"counters_note\":\"Vermogensopdrachten gaan naar het werkgeheugen; stand-by en laadgrenzen naar het flashgeheugen (zo min mogelijk). Relais telt de wissels tussen leveren, laden en uit.\",\"last_error\":\"Laatste fout: {error}\",\"no_sets\":\"Geen sets.\",\"events\":\"Gebeurtenissen\",\"refresh\":\"Vernieuwen\",\"no_events\":\"Nog geen gebeurtenissen sinds de laatste start.\",\"kind\":{\"control\":\"Regeling\",\"mode\":\"Modus\",\"live\":\"Sturen\",\"airco\":\"Buiten de accu\",\"write\":\"Flash\",\"warning\":\"Let op\"},\"event\":{\"reason_code\":\"Reden: {code}\",\"mode\":\"Modus: {mode}\",\"live\":\"Live sturen aan\",\"shadow\":\"Live sturen uit (schaduwmodus)\",\"test\":\"Schrijftest {power} W\",\"test_end\":\"Schrijftest klaar\",\"second_controller\":\"Iets anders stuurt de set ook (tweede regelaar)\",\"smartmode_reverted\":\"{set}: {count}× in een uur teruggevallen op eigen sturing\",\"excluded_on\":\"{name} buiten de accu: {kw}\",\"excluded_off\":\"{name} niet meer buiten de accu\",\"flash\":\"{set}: {cause} in het flashgeheugen geschreven\",\"max_limit\":\"{set}: {parts} W (niet door ZEPHYR)\",\"max_limit_blocked\":\"{set}: {parts} W (geblokkeerd, niet door ZEPHYR)\",\"max_charge\":\"max. laden {from} → {to}\",\"max_deliver\":\"leveren {from} → {to}\",\"packs\":\"{set}: {from} → {to} packs, {kwh_from} → {kwh_to} kWh\",\"excluded_many\":\"{n} verbruikers\",\"set_meter_mismatch\":\"{set}: meter en set wijken al 10 minuten af ({w}, {pct} %)\",\"charge_max\":\"{set}: laadgrens {from} → {to} W op jouw verzoek\",\"charge_max_not\":\"{set}: laadgrens {to} W niet geschreven: {why}\",\"max_limit_own\":\"{set}: laadgrens {w} W (door jou via ZEPHYR)\"},\"cause\":{\"standby\":\"stand-by\",\"soc_limits\":\"laadgrenzen\",\"test\":\"schrijftest\",\"grid_reverse\":\"terugleverblokkade\"},\"counters_shadow\":\"Opdrachten, laatste 24 uur (schaduw)\",\"shadow_counts\":\"Schaduwmodus: geteld wat ZEPHYR zou sturen. Er is niets naar de set geschreven; Mislukt telt alleen echte schrijfacties.\",\"profile\":\"Verbruiksprofiel\",\"workday\":\"Werkdag\",\"weekend\":\"Weekend\",\"profile_source\":\"Geleerd verbruik per uur, waarmee de planner rekent. Bron: {source}.\",\"profile_total\":\"Huis per dag: {kwh} kWh\",\"profile_airco\":\"{what} {kwh} kWh (niet uit de accu)\",\"profile_house\":\"Huis (zonder {what})\",\"profile_airco_legend\":\"{What}\",\"profile_learned\":\"nog niet geleerd ({n} van 24 wel): de planner rekent daar met het gemiddelde, {mean} kWh per uur\",\"profile_hour\":\"{hour}:00 · huis {house} kWh · {what} {airco} kWh · {n}× gemeten\",\"profile_empty_workday\":\"Nog geen werkdagen geleerd. Tot dan rekent de planner elk uur met het gemiddelde ({mean} kWh).\",\"profile_empty_weekend\":\"Nog geen weekenddagen geleerd. Tot dan rekent de planner op zaterdag en zondag elk uur met het gemiddelde ({mean} kWh).\",\"check_title\":\"Plan tegen werkelijkheid\",\"check_intro\":\"Wat het plan van de avond ervoor verwachtte, naast wat er gebeurde. Laatste {n} hele dagen; alleen kwartieren waarvoor een plan was.\",\"check_none\":\"Nog geen hele dag met een plan van de dag ervoor. Dit vult zich vanaf morgen.\",\"check_expected\":\"Verwacht\",\"check_actual\":\"Gemeten\",\"check_diff\":\"Verschil\",\"check_daily\":\"Gem. per dag ernaast\",\"check_per_day\":\"Per dag: {metric}\",\"check_partial\":\"{n} van {of} kwartieren met een plan\",\"m_load\":\"Verbruik huis\",\"m_solar\":\"Zon\",\"m_import\":\"Afname\",\"m_export\":\"Teruglevering\",\"m_cost\":\"Kosten\",\"energy_title\":\"Energietellers\",\"energy_sub\":\"De eigen tellers van ZEPHYR per set (kWh sinds de start), met wat er na een gat is aangevuld\",\"energy_charged\":\"Geladen\",\"energy_discharged\":\"Geleverd\",\"energy_solar\":\"Zon\",\"energy_estimated\":\"Geschat\",\"energy_failed\":\"Mislukte uitlezingen\",\"energy_total\":\"Totaal\",\"energy_open\":\"Set niet bereikbaar sinds {since}: wordt aangevuld zodra hij terug is.\",\"energy_open_restart\":\"Herstart sinds {since}: wordt aangevuld bij het eerste rapport.\",\"energy_gaps\":\"Laatste gaten\",\"energy_no_gaps\":\"Geen gaten: de tellers liepen zonder onderbreking.\",\"energy_m_none\":\"niets aan te vullen\",\"energy_m_interpolate\":\"doorgetrokken\",\"energy_m_soc\":\"uit de SOC\",\"energy_restart\":\"herstart\",\"energy_nothing\":\"0 kWh\",\"energy_note\":\"Geschat = aangevuld na een gat (doorgetrokken bij korte gaten, anders uit het verschil in SOC). Mislukte uitlezingen tellen sinds de start van ZEPHYR.\",\"peaks_title\":\"Korte pieken\",\"peaks_line\":\"Korte pieken uit het net: vandaag {today} ({n}×), gemiddeld {mean} per dag\",\"peaks_info\":\"Plotselinge stijgingen van meer dan 800 W (zoals een Quooker) volgt ZEPHYR de eerste 10 s niet. Dat scheelt schrijfacties en heen-en-weer regelen; deze energie komt uit het net.\",\"peaks_bars\":\"Korte pieken per dag, laatste 14 dagen\",\"peaks_note\":\"Na een herstart van HA begint deze reeks opnieuw.\",\"appl_title\":\"Apparaatprofielen\",\"appl_empty\":\"Nog geen apparaten. Voeg ze toe bij Apparaten en diensten → ZEPHYR → Apparaat toevoegen.\",\"appl_learned\":\"geleerd uit {n} programma's\",\"appl_default\":\"standaardprofiel\",\"appl_per_run\":\"{kwh} en {time} per programma\",\"appl_plug\":\"met stekker\",\"appl_noplug\":\"zonder stekker\",\"appl_running\":\"Draait nu\",\"appl_chart\":\"Vermogen per minuut van een programma, tot {max} W\",\"appl_max\":\"max. {w} W\",\"kind_washer\":\"wasmachine\",\"kind_dryer\":\"droger\",\"kind_dishwasher\":\"vaatwasser\",\"kind_other\":\"overig\",\"sec_planner\":\"Planner\",\"sec_measure\":\"Meting en set\",\"sec_log\":\"Logboek\",\"energy_gaps_all\":\"Alle {n} gaten tonen\",\"energy_gaps_less\":\"Minder tonen\",\"relay_days\":\"Schakelingen per dag · {set}\",\"day\":\"Dag\",\"relay_total\":\"Totaal (set)\",\"relay_total_tip\":\"wat de set zelf meldde (acStatus, anders packState)\",\"cause_start\":\"Start\",\"cause_stop\":\"Stop\",\"cause_direction\":\"Richting\",\"cause_standby\":\"Stand-by\",\"cause_set\":\"Set zelf\",\"cause_start_tip\":\"stil → laden of leveren\",\"cause_stop_tip\":\"naar 0 W\",\"cause_direction_tip\":\"laden ↔ leveren\",\"cause_standby_tip\":\"naar stand-by\",\"cause_set_tip\":\"wat de set zelf deed, bijv. vol\",\"relay_mismatch\":\"Op deze dag schakelde het relais van de set {n} keer of vaker, veel meer dan ZEPHYR vroeg. Dat slijt het relais.\",\"appl_base_load\":\"Dit apparaat draait altijd; het zit al in het basisverbruik.\",\"run_start\":\"Begin\",\"run_minutes\":\"Duur\",\"run_peak\":\"Piek\",\"run_counts\":\"Telt\",\"run_counted\":\"telt mee\",\"run_not_counted\":\"telt niet\",\"run_reason_too_small\":\"te weinig energie voor een programma van dit soort apparaat\",\"run_reason_no_heating\":\"geen verwarmingselement gezien (≥ 1 000 W)\",\"run_reason_other\":\"geen programma van dit soort apparaat\",\"runs_all\":\"alle {n} programma's\",\"runs_less\":\"minder programma's\",\"appl_base_w\":\"Basis van de stekker: {w}\",\"appl_kind_more\":\"Meer over wat als programma telt\",\"appl_kind_tip\":\"Vaatwasser, wasmachine en condensdroger: een programma telt alleen met een verwarmingselement en genoeg energie. Een warmtepompdroger heeft geen element nodig.\",\"run_merged\":\"{n} samengevoegd\",\"exec_all\":\"Alle {n} dagen tonen\",\"exec_title\":\"Uitvoering per dag\",\"exec_quarters\":\"{n} kwartieren\",\"exec_missed\":\"{n} niet uitgevoerd\",\"exec_min\":\"{n} min\",\"exec_twin\":\"tegen de schaduw\",\"exec_twin_tip\":\"Vergeleken met wat ZEPHYR gedaan zou hebben (schaduw).\",\"exec_why\":{\"full\":\"vol\",\"empty\":\"leeg\",\"idle_small\":\"kleine vraag\",\"switching\":\"schakelen\",\"standby_mode\":\"stand-by\",\"no_set\":\"geen set\",\"blocked\":\"geblokkeerd\",\"temperature\":\"temperatuur\",\"calibrating\":\"kalibratie\",\"p1_lost\":\"geen netmeter\",\"p1_stale\":\"netmeting verouderd\",\"p1_missing\":\"geen netmeter\",\"p1_too_slow\":\"netmeter te traag\",\"p1_probe\":\"test netmeter\",\"p1_hold_fixed\":\"netmeter stil: vast\",\"plan_charge_wait\":\"wacht\",\"delivering\":\"leveren\",\"charging_solar\":\"zon laden\",\"charging_solar_skipped\":\"zon te weinig\",\"not_expensive\":\"prijs niet hoog\",\"no_prices\":\"geen prijzen\",\"recharge_min\":\"bijladen\",\"fast_charge\":\"snel laden\",\"fast_discharge\":\"snel ontladen\",\"plan_hold\":\"vasthouden\",\"plan_charge\":\"laden\",\"plan_export\":\"terugleveren\",\"pulsing_load\":\"pulserende last\",\"keep_awake\":\"wakker houden\",\"peak_shaving\":\"kwartierpiek\",\"peak_exceeded\":\"piek overschreden\",\"plan_hold_export\":\"vasthouden\",\"plan_export_solar\":\"eigen zon naar het net\",\"plan_buffer_hold\":\"buffer vasthouden\",\"reserve_charge\":\"reserve\",\"peak_reserve_hold\":\"reserve voor pieken\",\"plan_buffer_peak_hold\":\"buffer en reserve voor pieken\",\"bonus_no_export\":\"zonnebonus: alleen huis\",\"passing_offgrid\":\"doorgeven naar het off-grid stopcontact\",\"passing_solar\":\"zon direct naar het huis\",\"empty_solar\":\"accu leeg: alleen de zon naar het huis\"},\"exec_changed\":\"Plan bijgesteld: {n} kwartieren anders dan het dagplan\",\"changed_by\":\"door {why}\",\"changed_why\":{\"settings\":\"instelling\",\"prices\":\"nieuwe prijzen\",\"forecast\":\"zonneverwachting\",\"start\":\"herstart\",\"replan\":\"herberekening\"},\"cons_title\":\"Grote verbruikers: verwacht en gemeten\",\"cons_intro\":\"Verbruikers op buitentemperatuur: wat ZEPHYR voor de dag verwachtte tegen wat de tellers maten.\",\"cons_days\":\"{n} dagen\",\"cons_per_day\":\"Per dag\",\"cons_row\":\"verwacht {exp}, gemeten {act}\",\"cons_dd\":\"{n} graaddagen\",\"power_switches\":\"Schakelingen\",\"power_switches_tip\":\"hoe vaak de set ging laden of leveren (op vermogen)\",\"power_switches_day_tip\":\"gaan laden: {charge} · gaan leveren: {deliver} · waarvan door ZEPHYR gevraagd: {own}\",\"status_switches\":\"Statuswissels (set)\",\"status_switches_tip\":\"wat de set zelf meldde (acStatus, anders packState)\",\"full_idle\":\"waarvan vol in rust\",\"full_idle_tip\":\"statuswissels die de set zelf maakte met een volle accu in rust (0 W, limieten 0)\",\"read_only_elsewhere\":\"Ook in Zendure-HA (alleen lezen): {sets}. Verander daar geen instellingen van de set. Staat Operation niet meer op Off, dan gaat ZEPHYR terug naar de schaduwmodus.\",\"ht_title\":\"Huis op buitentemperatuur\",\"ht_sub\":\"Huisverbruik per dag (zonder de verbruikers die apart tellen) tegen de graaddagen onder {c} °C.\",\"ht_sub_cool\":\"Huisverbruik per dag (zonder de verbruikers die apart tellen) tegen de koelgraaddagen boven {c} °C.\",\"ht_active\":\"Per graaddag ±{a} kWh extra.\",\"ht_more_tomorrow\":\"Morgen verwacht +{kwh} kWh (kouder dan deze weken).\",\"ht_less_tomorrow\":\"Morgen verwacht −{kwh} kWh (zachter dan deze weken).\",\"ht_more_today\":\"Vandaag verwacht +{kwh} kWh (kouder dan deze weken).\",\"ht_less_today\":\"Vandaag verwacht −{kwh} kWh (zachter dan deze weken).\",\"ht_days\":\"Nog {n} van {of} dagen; daarna rekent het plan ermee.\",\"ht_spread\":\"Nog niet genoeg verschil in temperatuur gezien.\",\"ht_no_slope\":\"Geen duidelijk verband met de buitentemperatuur; het plan rekent er niet mee.\",\"ht_x\":\"graaddagen\",\"ht_x_cool\":\"koelgraaddagen\",\"ht_point\":\"{date}: {x} graaddagen, {kwh} kWh\",\"ht_removed\":\"weggelaten\",\"ht_n\":\"{n} dagen\",\"sf_title\":\"Zonneverwachting\",\"sf_on_pill\":\"correctie aan\",\"sf_off_pill\":\"correctie uit\",\"sf_learning\":\"ZEPHYR leert nog. Na een nacht staat hier hoe goed de verwachting klopt.\",\"sf_err_raw\":\"Gemiddelde fout per dag, verwachting\",\"sf_err_corr\":\"Met correctie van ZEPHYR\",\"sf_bias_high\":\"gemiddeld {kwh} te hoog\",\"sf_bias_low\":\"gemiddeld {kwh} te laag\",\"sf_days\":\"Over {n} dagen. De correctie is per dag berekend zonder die dag zelf.\",\"sf_chart\":\"Zonneverwachting en echte opwek per dag\",\"sf_actual\":\"echte opwek\",\"sf_forecast\":\"verwachting\",\"sf_corrected\":\"gecorrigeerd\",\"sf_band\":\"10–90 %\",\"sf_on\":\"De correctie staat aan: de planner rekent met de gecorrigeerde verwachting.\",\"sf_off\":\"De correctie staat uit: hij staat hier alleen ter vergelijking.\",\"sf_setting\":\"Naar de instelling\",\"sf_learned\":\"Wat ZEPHYR leerde\",\"sf_per_month\":\"Per maand\",\"sf_per_hour\":\"Per uur\",\"sf_n_days\":\"{n} dagen\",\"sf_shade\":\"schaduw?\",\"sf_ceiling\":\"{n} uren hebben een plafond: het meeste dat de panelen op dat uur ooit leverden.\",\"causes_title\":\"Waarom anders dan gepland\",\"causes_sum_more\":\"De laatste {n} dagen was het {total} duurder dan gepland; {eur} daarvan kwam door {cause}.\",\"causes_sum_more_plain\":\"De laatste {n} dagen was het {total} duurder dan gepland.\",\"causes_sum_less\":\"De laatste {n} dagen was het {total} goedkoper dan gepland.\",\"causes_sum_regret\":\"Met perfecte kennis vooraf was het {eur} goedkoper geweest ({n} dagen).\",\"causes_cheaper\":\"goedkoper\",\"causes_dearer\":\"duurder\",\"causes_diff\":\"verschil\",\"causes_regret\":\"beter kon\",\"cause_load\":\"verbruik\",\"cause_solar\":\"zon\",\"cause_execution\":\"uitvoering\",\"cause_plan_changed\":\"later plan\",\"cause_rest\":\"rest\",\"cause_load_lc\":\"het verbruik\",\"cause_solar_lc\":\"de zon\",\"cause_execution_lc\":\"de uitvoering\",\"cause_plan_changed_lc\":\"een later plan\",\"cause_rest_lc\":\"de rest\",\"causes_how\":\"Hoe dit gerekend is\",\"causes_how_text\":\"Per dag vergelijkt ZEPHYR het plan van de dag ervoor met wat er gebeurde. Verbruik en zon: wat het kostte dat die anders waren dan voorspeld. Uitvoering: de regelaar deed niet wat het plan vroeg. Later plan: een nieuwer plan koos anders. Rest: wat overblijft (prijzen, afronding). Beter kon: dezelfde dag 's nachts opnieuw gepland met alles wat gemeten is; het verschil met de echte kosten. Het is een benadering: met perfecte kennis kan niemand plannen.\",\"charge_max_why\":{\"shadow\":\"schaduwmodus\",\"not_supported\":\"set niet bereikbaar of maximum onbekend\",\"too_high\":\"hoger dan het model aankan\",\"flash_limit\":\"flashlimiet bereikt\",\"not_sent\":\"de set nam de opdracht niet aan\"}}"),
		savings: {
			title: "Besparing door de accu",
			period: "Periode",
			p_today: "Vandaag",
			p_week: "Deze week",
			p_month: "Deze maand",
			p_year: "Dit jaar",
			saved: "bespaard",
			lost: "verloren",
			without: "Zonder accu",
			no_data: "Nog geen gegevens voor deze periode.",
			incomplete: "{n} van {total} kwartieren zonder gegevens; de bedragen zijn dan te laag.",
			solar_partial: "Zon over {n} van {total} kwartieren.",
			days_title: "Per dag, laatste 30 dagen",
			days_total: "Samen {amount} over {n} dagen.",
			unknown: "onbekend",
			day_incomplete: "onvolledig",
			leg_win: "Bespaard",
			leg_loss: "Verloren",
			leg_part: "Dag onvolledig",
			split_title: "Waar het vandaan komt, {period}",
			solar_part: "Zon vastgehouden",
			solar_part_help: "Zon die overdag in de accu ging en 's avonds of 's nachts het huis voedde, in plaats van terug te leveren tegen een lagere prijs.",
			trade_part: "Prijsverschil",
			trade_part_help: "Uit het net laden als stroom goedkoop is en leveren als die duur is. Na verlies; kan negatief zijn als het verschil te klein was.",
			charged: "geladen",
			delivered: "geleverd",
			per_kwh: "bespaard per geleverde kWh",
			notes_title: "Wat telt mee",
			note_compare: "Vergelijking: hetzelfde huis en dezelfde zon, één keer met en één keer zonder accu, met je eigen tarieven per kwartier.",
			note_fixed: "Vaste kosten (vastrecht, netbeheer) zijn met en zonder accu gelijk en tellen niet mee.",
			note_saldering: "Saldering loopt tot {date}; tot dan is teruglevering bijna evenveel waard als afname, en levert zon vasthouden minder op.",
			note_since: "Het kostenlogboek loopt sinds {date}; daarvoor is er niets bekend.",
			ps_today: "Vandaag",
			ps_week: "Week",
			ps_month: "Maand",
			ps_year: "Jaar",
			note_hourly: "Dagen vóór {date} zijn achteraf teruggerekend uit de uurstatistiek van HA, met dezelfde rekenwijze maar per uur in plaats van per kwartier: iets minder precies.",
			day_hourly: "teruggerekend per uur",
			leg_hourly: "Teruggerekend per uur",
			optional: "optioneel",
			choose_entity: "Kies of typ een entiteit",
			bf_title: "Eerdere dagen terugrekenen",
			bf_intro: "Het kostenlogboek meet sinds {date}. Voor de dagen daarvoor rekent ZEPHYR de besparing terug uit de uurstatistiek van Home Assistant: de tellers van je netmeter (uit Instellingen), de laad- en leverteller van de accu, zon en prijs.",
			bf_first: "Vanaf",
			bf_charge: "Accu geladen (energieteller, kWh)",
			bf_discharge: "Accu geleverd (energieteller, kWh)",
			bf_solar: "Zon (energieteller)",
			bf_price: "Prijs",
			bf_help: "Kies de tellers van de set uit de periode vóór ZEPHYR, bijvoorbeeld die van de vorige integratie. Uren zonder tellerstand tellen niet mee; uren zonder prijs krijgen geen bedrag. Nog een keer terugrekenen vervangt de vorige keer.",
			bf_run: "Terugrekenen",
			bf_busy: "Bezig…",
			bf_clear: "Teruggerekende dagen weghalen ({n})",
			bf_done: "{n} dagen teruggerekend ({first} – {last}). {skipped} uur zonder tellerstand, {unpriced} uur zonder prijs.",
			bf_nothing: "Geen dagen om terug te rekenen in deze periode.",
			bf_removed: "{n} teruggerekende dagen weggehaald.",
			bf_err_no_counters: "Kies eerst de tellers van je netmeter (afname en teruglevering) in Instellingen → Bronnen.",
			bf_err_no_battery_counters: "Kies de laad- en leverteller van de accu.",
			bf_err_entity_missing: "Niet gevonden: {entities}.",
			bf_err_bad_date: "Ongeldige datum.",
			bf_err_no_connection: "Geen verbinding met Home Assistant.",
			bf_price_ez: "EnergyZero (marktprijs NL per uur, wordt opgehaald)",
			bf_price_sensor: "Een sensor met statistiek in HA",
			bf_price_pick: "Prijssensor",
			bf_ez_failed: "EnergyZero gaf voor {n} dag(en) geen prijzen; probeer het later nog eens.",
			title_solar: "Besparing door zon en accu",
			without_both: "Zonder zon en accu",
			sun_group: "Zon",
			sun_direct: "Zon direct gebruikt",
			sun_direct_help: "zon die het huis meteen gebruikte, in plaats van stroom te kopen.",
			sun_export: "Zon teruggeleverd",
			sun_export_help: "Zon die naar het net ging; tot 2027 bijna evenveel waard als afname, plus 10 % bonus overdag.",
			sun_bonus: "Waarvan zonnebonus {euro}.",
			sun_after_saldering: "Vanaf 1-1-2027 levert teruglevering alleen marktprijs + opslag + bonus op.",
			battery_group: "Accu",
			sun_total: "zon",
			self_consumption: "zelf gebruikt",
			note_solar: "Zon = wat je zonder zonnepanelen méér had betaald: direct verbruik tegen de inkoopprijs en teruglevering tegen de terugleverprijs.",
			battery_only: "Alleen accu",
			day_split: "zon {sun}, accu {bat}",
			day_estimated: "deels geschat",
			leg_sun: "Zon",
			leg_estimated: "Deels geschat",
			bf_soc: "Laadtoestand accu (%)",
			bf_warn_pv: "Let op: deze tellers zijn van een andere Zendure-integratie en bevatten de zonnepanelen op de set; in de zomer telt die zon dan als accu.",
			cost_today: "Kosten vandaag",
			cost_week: "Kosten deze week",
			cost_month: "Kosten deze maand",
			cost_year: "Kosten dit jaar",
			p_yesterday: "Gisteren",
			ps_yesterday: "Gist.",
			no_yesterday: "Nog geen volledige dag",
			yesterday_short: "Gisteren heeft maar {n} kwartieren in het logboek (bijvoorbeeld omdat HA uit stond); de bedragen zijn dan te laag.",
			cost_yesterday: "Kosten gisteren",
			rp_title: "Een dag herstellen",
			rp_intro: "Een teller die versprong (bijvoorbeeld een zonteller die terugkwam met een veel te hoge stand) bederft de besparing van die dag. ZEPHYR kan de kwartieren van de dag opnieuw opbouwen en de besparing vanaf die dag opnieuw berekenen.",
			rp_suspect: "De zonopbrengst van {date} lijkt niet te kloppen ({kwh} kWh; de hoogste dag van de 30 ervoor: {highest} kWh). Opnieuw berekenen?",
			rp_button: "Deze dag opnieuw berekenen",
			rp_date: "Dag",
			rp_counters: "Tellers",
			rp_c_solar: "Zon",
			rp_c_grid: "Net",
			rp_c_all: "Zon en net",
			rp_import: "afname",
			rp_export: "teruglevering",
			rp_mode: "Methode",
			rp_m_statistics: "Uit de statistiek van Home Assistant",
			rp_m_estimate: "Schatten (alleen zon)",
			rp_confirm_statistics: "De kwartieren van {date} worden opnieuw opgebouwd uit de langetermijnstatistiek van de tellers in Home Assistant; kwartieren boven de grens van de teller tellen als sprong. De besparing wordt vanaf die dag opnieuw berekend. Dit past het opgeslagen logboek aan.",
			rp_confirm_estimate: "De zonwaarden van {date} worden vervangen door een schatting uit dezelfde kwartieren van de dagen eromheen. De besparing wordt vanaf die dag opnieuw berekend, en de dag telt niet meer mee voor de controle van de zonneverwachting. Dit past het opgeslagen logboek aan.",
			rp_yes: "Ja, opnieuw berekenen",
			rp_cancel: "Annuleren",
			rp_busy: "Bezig…",
			rp_done: "{date} opnieuw berekend: {totals}.",
			rp_err_no_quarters: "Het kostenlogboek heeft geen kwartieren van die dag.",
			rp_err_no_counters: "Deze tellers zijn niet ingesteld bij Instellingen → Bronnen.",
			rp_err_no_statistics: "Home Assistant heeft geen statistiek van deze tellers voor die dag.",
			rp_err_estimate_solar_only: "Schatten kan alleen voor zon.",
			rp_err_bad_date: "Ongeldige datum.",
			rp_err_no_connection: "Geen verbinding met Home Assistant.",
			rp_pick: "Kies een dag",
			rp_other: "Andere datum…",
			rp_confirm: "Klopt, niet meer melden",
			solar_from_sets: "Zon gemeten door de sets. Heb je ook een omvormer met panelen, kies dan zijn teller onder",
			solar_from_sets_link: "Bronnen → Zon",
			use_title: "Verbruik per apparaat",
			use_consumer: "Apparaat",
			use_cost: "Kosten",
			use_rest: "Overig huis",
			use_total: "Totaal",
			use_battery: "waarvan {kwh} uit de accu",
			use_partial: "De meter miste een deel van deze periode.",
			use_note: "Kosten per kwartier: het verbruik tegen de inkoopprijs van dat kwartier, ook als de stroom uit de accu of van de zon kwam. Wat de accu en de zon schelen, staat bij de besparing. Overig huis is de rest die geen eigen meter heeft.",
			tools: "Hulpmiddelen",
			tools_sub: "eerdere dagen terugrekenen · een dag herstellen",
			notes_sub: "hoe de besparing berekend wordt",
			leg_unsure: "Een uur of meer geschat of ontbrekend",
			days_hint: "Wijs of tik een dag aan",
			day_est_q: "{t} geschat",
			day_miss_q: "{t} ontbreekt",
			hours: "{h} uur",
			use_hourly_one: "1 dag teruggerekend per uur",
			use_hourly: "{n} dagen teruggerekend per uur",
			pb_title: "Terugverdientijd",
			pb_basis_measured: "prognose, uit de besparing tot nu",
			pb_basis_export: "prognose, uit je eerdere teruglevering",
			pb_years: "jaar",
			pb_sub: "≈ {y} jaar en {m} maanden · rond {ready}",
			pb_done: "Terugverdiend",
			pb_of: "{done} van {total}",
			pb_per_year: "Besparing per jaar",
			pb_purchase: "Aanschaf",
			pb_left: "Nog terug",
			pb_months: "Besparing per maand",
			pb_measured: "gemeten",
			pb_expected: "verwacht (seizoen)",
			pb_note_measured: "Gemeten sinds {since}; de maanden zonder meting zijn geschat met het seizoen. De terugverdientijd telt vanaf de start.",
			pb_note_export: "De accu telt nog niet lang genoeg mee: prognose met {kwh} kWh, {eff} % rendement en {export} kWh teruglevering per jaar uit je meter.",
			pb_pending: "ZEPHYR haalt je teruglevering van het afgelopen jaar op; de prognose volgt zo.",
			pb_sub_nodate: "≈ {y} jaar en {m} maanden",
			pb_prev: "Vorig jaar",
			pb_next: "Volgend jaar",
			pb_measured_sum: "gemeten {eur}",
			pb_expected_sum: "verwacht {eur}",
			pb_basis_measured_nnm: "prognose, uit de besparing tot nu, zonder saldering"
		},
		flow: {
			title: "Nu",
			solar: "Zon",
			house: "Huis",
			airco: "waarvan {what} {w}",
			none: "geen",
			balanced: "op nul",
			shadow_chip: "Schaduw",
			s_idle: "Er loopt nu bijna geen stroom.",
			s_solar_house: "zon {w} naar het huis",
			s_solar_battery: "zon {w} naar de accu",
			s_export: "{w} teruglevering",
			s_grid_house: "net {w} naar het huis",
			s_grid_battery: "net {w} naar de accu",
			s_battery_house: "accu {w} naar het huis",
			grid: "Net",
			grid_in: "Afname",
			grid_out: "Teruglevering",
			charging: "Accu laadt",
			delivering: "Accu levert",
			battery: "Accu",
			estimated: "geschat",
			curtailed: "Afgeknepen tot {pct} %",
			inverter_off: "Omvormer uit",
			export_blocked: "Teruglevering geblokkeerd"
		},
		stroom: {
			zero_title: "Nul op de meter vandaag",
			zero_sub: "Tijd dat de meter binnen ±{band} W van zijn doel bleef, zolang ZEPHYR stuurde",
			zero_empty: "ZEPHYR heeft vandaag nog niet op nul gestuurd.",
			zero_shadow: "ZEPHYR stuurt niet (schaduw): er is geen score.",
			zero_good: "goed · doel {goal}",
			zero_low: "onder het doel van {goal}",
			zero_in: "binnen ±{band} W",
			zero_import: "afname",
			zero_export: "teruglevering",
			zero_idle: "niet op nul (laden, vasthouden, schaduw)",
			zero_strip: "Per 5 minuten: binnen de band, afname, teruglevering of niet op nul",
			zero_imported: "Afgenomen tijdens sturen",
			zero_exported: "Teruggeleverd tijdens sturen",
			zero_mean: "Gem. afwijking",
			routes_title: "Energie per route vandaag",
			routes_sub: "Waar de stroom vandaan en heen ging, 00:00–{until} (per kwartier geschat)",
			routes_none: "Nog geen afgesloten kwartier vandaag.",
			src_solar: "Zon",
			src_grid: "Net",
			src_battery: "Accu",
			to_house: "huis",
			to_battery: "accu",
			to_grid: "net",
			self_use: "Zelf gebruikt van de zon",
			own_source: "Huisverbruik uit eigen bron",
			grid_battery_price: "Net → accu, gem. prijs",
			airco_sub: "Telt mee in het huis, maar de accu voedt hem niet",
			airco_share: "{share} van het huisverbruik",
			airco_fed: "Gevoed door",
			airco_price: "Gem. prijs",
			reg_title: "Regeling · laatste 10 minuten",
			reg_sub: "Of ZEPHYR snel genoeg bijstuurt en de accu doet wat gevraagd wordt",
			reg_empty: "Nog geen metingen sinds de start.",
			reg_p1: "Netmeter t.o.v. doel (afname +)",
			reg_battery: "Accu (+ laden, − leveren)",
			reg_ago: "−{m} min",
			reg_now: "nu",
			reg_dev: "Netmeter t.o.v. doel",
			reg_sp: "gevraagd aan accu",
			reg_bat: "accu werkelijk",
			reg_idle: "niet op nul",
			reg_shadow: "schaduw: ZEPHYR stuurt niet",
			reg_recovery: "Hersteltijd na een piek (mediaan)",
			reg_seconds: "{s} s",
			reg_follow: "Accu volgt opdracht, gem. verschil",
			reg_peaks: "Pieken > 150 W",
			devices_title: "Verbruikers vandaag",
			devices_sub: "Per apparaat met een eigen stekker of meter (kWh, 00:00–nu)",
			rest: "Overig huis",
			airco_not_battery: "Niet uit de accu",
			airco_fed_line: "zon {solar} · net {grid}",
			house_total: "Huis totaal",
			devices_hint: "Voeg apparaten met een slimme stekker toe bij Instellingen → Verbruikers → Toevoegen.",
			kind_airco: "Airco",
			kind_washer: "Wasmachine",
			kind_dishwasher: "Vaatwasser",
			kind_dryer_heat_pump: "Droger",
			kind_dryer_condenser: "Droger",
			kind_other: "Apparaat",
			devices_all: "Toon alle {n} verbruikers",
			devices_less: "Minder tonen",
			airco_not_battery_many: "Niet uit de accu",
			incomplete: "onvolledig",
			incomplete_tip: "Een deel van vandaag is van vóór de meting van dit verbruik; dit getal is dus te laag.",
			airco_blocked_at: "geblokkeerd bij: {modes}",
			idle_small: "Stil door kleine vraag (24 u)",
			idle_small_v: "{d}, {kwh} van het net, {n}×",
			hm: "{h} u {m} min",
			min: "{n} min",
			one_meter: "één meter",
			unit_heating: "{name} verwarmt",
			unit_cooling: "{name} koelt",
			unit_on: "{name} aan",
			unit_idle: "{name} rust",
			unit_off: "{name} uit",
			kind_heat_pump: "Warmtepomp",
			outdoor_note: "vermogen gemeten op de buitenunit, samen met {names}",
			kind_ev: "Laadpaal",
			kind_quooker: "Quooker",
			rename: "Naam wijzigen",
			give_name: "Geef een naam",
			own_power_meter: "Vermogensmeter",
			meter_gone: "weg"
		},
		appl: {
			title: "Apparaten plannen",
			running: "Draait nu",
			today: "vandaag",
			tomorrow: "morgen",
			calculating: "beste start wordt berekend…",
			tap: "Tik om te plannen",
			per_run: "~{euro} per keer",
			start: "start",
			and: "en",
			after_wash: "na de was",
			cheaper: "{euro} goedkoper dan nu",
			tap_plan: "Plannen",
			tap_more: "Nog een keer plannen",
			runs_one: "1 keer",
			runs: "{n} keer",
			tap_max: "Maximaal {n} gepland; met ✕ wis je de laatste",
			clear_one: "Gepland programma wissen",
			clear_last: "Laatste geplande programma wissen"
		},
		house: {
			title: "Nu",
			sub: "Stroom in huis en omgeving",
			roof: "Zonnepanelen (dak)",
			shed_solar: "Zonnepanelen (schuur)",
			battery: "Accu",
			charging: "Laden",
			delivering: "Leveren",
			idle: "Rust",
			ev: "Laadpaal",
			grid: "Net",
			import: "Afname",
			export: "Teruglevering",
			rest: "Overig",
			sun: "Zon",
			production: "(productie)",
			charging_l: "(laden)",
			delivering_l: "(leveren)",
			idle_l: "(rust)",
			consumers: "Verbruikers",
			house: "(huis)",
			ev_sub: "(elektrische auto)",
			import_l: "(afname)",
			export_t: "Net → op nul",
			export_l: "(teruglevering)",
			home: "Huis",
			total: "Totaal",
			rest_of: "waarvan overig",
			to_battery: "→ accu",
			to_house: "→ huis",
			to_grid: "→ net",
			src_sun: "Zon",
			src_batt: "Accu",
			src_grid: "Net",
			dst_house: "huis",
			dst_battery: "accu",
			dst_grid: "net",
			shed_short: "Schuur",
			roof_short: "Dak",
			import_t: "Afname",
			export_t2: "Teruglevering",
			grid_zero: "Op nul",
			roof_box: "Zonnepanelen dak",
			shed_box: "Zonnepanelen schuur",
			not_from_battery: "niet uit de accu",
			shared_meter: "gedeelde meter",
			shared_with: "samen met {name}",
			measured_shadow: "Schaduwmodus: gemeten, wat er nu echt gebeurt. Plan → Nu toont wat ZEPHYR zou doen.",
			battery_sets: "Accu · {n} sets",
			sets_n: "{n} sets",
			empty: "Leeg",
			empty_l: "(leeg)",
			full: "Vol",
			full_l: "(vol)"
		},
		picture: {
			title: "Plaatje op Stroom",
			default: "Standaard huis",
			own: "Eigen afbeelding",
			note: "Je afbeelding blijft in je eigen Home Assistant. JPG, PNG of WebP; ZEPHYR verkleint hem vóór het uploaden.",
			pick: "Kies een onderdeel en tik op het plaatje: eerst waar het vak komt, dan waar de lijn aansluit.",
			step_box: "Tik waar het vak van {item} komt.",
			step_point: "Tik waar de lijn van {item} aansluit.",
			hide: "Verbergen",
			show: "Tonen",
			reset: "Opnieuw plaatsen",
			replace: "Andere afbeelding",
			delete: "Afbeelding verwijderen",
			uploading: "Uploaden…",
			error: "Uploaden mislukt: {msg}",
			unplaced: "Nog niet geplaatst",
			hidden: "Verborgen",
			default_sub: "3 verdiepingen",
			alt: "Alternatief huis",
			alt_sub: "2 verdiepingen",
			old: "Oud huis",
			old_sub: "het plaatje tot nu toe",
			own_sub: "uploaden en plaatsen",
			schema: "Schema",
			schema_sub: "zonder plaatje",
			schema_note: "Bij het schema staan zon, net, accu en laadpaal om het huis, zonder plaatje. De verdieping per verbruiker wordt onthouden voor als je weer een huis kiest.",
			alt_note: "Bij het alternatieve huis staat wat op Zolder staat op de 1e verdieping; de keuze per verbruiker wordt onthouden.",
			battery_types: "Accutypes in het plaatje",
			battery_types_auto: "Automatisch",
			battery_types_on: "Altijd",
			battery_types_off: "Nooit",
			battery_types_hint: "Automatisch: bij één set het type (SolarFlow 2400 AC+ + 1 × AB3000L), bij meer sets alleen Accu met het aantal sets. Het volledige type staat in de tooltip.",
			sets_solar: "Panelen van de sets",
			sets_solar_shed: "Op de schuur",
			sets_solar_roof: "Op het dak",
			sets_solar_hint: "Waar de panelen van de sets in het plaatje staan.",
			sets_solar_none: "Geen"
		},
		version: {
			update: "Update {latest}",
			busy: "Bezig met bijwerken…",
			update_title: "ZEPHYR bijwerken naar {latest}?",
			update_text: "Nu: {running}. Marketplace installeert de nieuwe versie. Daarna moet Home Assistant opnieuw starten; tot dan draait {running} door.",
			update_do: "Bijwerken",
			notes: "Wat is er nieuw",
			update_other: "v{running} · update {latest}",
			restart: "Herstart nodig",
			restart_title: "Home Assistant herstarten?",
			restart_text: "Versie {installed} is geïnstalleerd, maar {running} draait nog. Na een herstart van Home Assistant draait {installed}.",
			restart_do: "Herstarten",
			restart_other: "v{running} · herstart nodig"
		},
		selfuse: {
			title: "Meting eigen verbruik",
			intro: "Meet hoeveel de set zelf verbruikt in stand-by en wakker op 0 W. Duurt ongeveer 2 uur. Doe het 's avonds, zonder zon, met de accu tussen 30 en 80 %.",
			blocked: {
				mode: "Zet de modus op Stand-by.",
				busy: "Er loopt al een meting of test.",
				no_sets: "Geen set bereikbaar.",
				other: "Kan nu niet starten."
			},
			to_standby: "Modus op Stand-by",
			per_phase: "Duur per fase",
			min: "{n} min",
			hm: "{h} u {m} min",
			total: "Totaal ongeveer {d}.",
			start: "Meting starten",
			again: "Opnieuw meten",
			phase_n: "Fase {n} van 2",
			phase: {
				standby: "Stand-by",
				awake: "Wakker op 0 W"
			},
			left: "Nog {phase} in deze fase · totaal nog {total}",
			started: "Gestart om {time}. Ververst elke 15 s.",
			set: "{n} · {when}",
			standby: "Stand-by: {w}",
			awake: "Wakker op 0 W: {w}",
			extra_pre: "Wakker kost",
			extra: "{w} extra",
			per_day: "(≈ {kwh} kWh per dag)",
			packs: "Uit de accu gemeten: {s} / {a}.",
			diverge: "De twee metingen lopen uiteen; meet nog eens.",
			attempt: "Laatste poging gestopt: {reason} ({when}).",
			attempt_kept: "Het resultaat hierboven blijft staan.",
			stop_btn: "Stoppen",
			stop: {
				live: "live sturen aan",
				mode: "modus gewijzigd",
				solar: "zon",
				offline: "set offline",
				user: "gestopt",
				restart: "herstart",
				other: "onbekende reden"
			},
			used: "Gebruikt in het plan: {w}",
			how_measured: "gemeten",
			how_anchors: "geschat tussen volle accu's, {n} periodes",
			how_days: "geschat uit {n} hele dagen",
			used_none: "Nog geen schatting: er zijn minstens 3 periodes tussen volle accu's of 3 hele dagen nodig.",
			show_periods: "Periodes",
			show_days: "Dagen",
			period_row: "{h} u · {w} W",
			period_full: "tussen volle accu's",
			period_empty: "tussen lege accu's",
			day_row: "{kwh} kWh in {h} u",
			recalibrated: "na kalibratie",
			no_data: "De meting gaf alleen nullen; de set meldt zijn eigen verbruik niet. ZEPHYR schat het uit de energiebalans.",
			how_both: "geschat uit {p} periodes ({a} W) en {d} dagen ({dw} W)",
			not_counted: "telt niet",
			not_counted_first_day: "telt niet: eerste dag",
			not_counted_outlier: "telt niet: uitschieter",
			how_model: "wat dit model in rust gebruikt, tot ZEPHYR het zelf gemeten of geleerd heeft"
		},
		aircos: {
			remove: "verwijderen",
			floor_there: "De verdieping van een airco kies je bij Verbruikers.",
			errors: {
				required: "Kies een energieteller.",
				bad_unit: "Geen W, kW, A of mA: kies een vermogens- of stroomsensor.",
				not_found: "Entiteit niet gevonden.",
				not_climate: "Kies een klimaatentiteit.",
				entity_missing: "Entiteit niet gevonden.",
				entity_domain: "Verkeerd soort entiteit.",
				heating_limit: "Tussen {min} en {max} °C.",
				not_weather: "Kies een weerentiteit.",
				cooling_limit: "Tussen {min} en {max} °C."
			},
			weather: "Weerverwachting",
			weather_auto: "Automatisch ({name})",
			weather_hint: "Voor de verwachte buitentemperatuur, en zonder eigen sensor ook voor het leren.",
			kinds: {
				airco: "Airco",
				heat_pump: "Warmtepomp",
				other: "Anders",
				ev: "Laadpaal",
				quooker: "Quooker"
			},
			kinds_head: {
				heat_pump: "Warmtepompen",
				airco: "Airco's",
				other: "Overige",
				ev: "Laadpalen",
				quooker: "Quookers"
			},
			kind_text_other: "Verbruiker",
			n_consumers: "{n} verbruikers",
			sets_breaker_no: "Nee",
			sets_breaker_L1: "L1",
			sets_breaker_L2: "L2",
			sets_breaker_L3: "L3",
			sets_breaker_all: "3 fasen",
			sets_breaker_hint: "De sets geven deze verbruiker voorrang: ze laden alleen met wat de automaat overlaat.",
			sets_breaker_meter: "Heeft een vermogensmeter nodig.",
			large: "grote verbruikers",
			large_cap: "Grote verbruikers"
		},
		bill: {
			title: "Energierekening · {period}",
			sub_month: "Wat je stroomrekening deze maand ongeveer wordt, inclusief vaste kosten. Toekomstig verbruik is geschat.",
			sub_year: "Alleen wat ZEPHYR gemeten of teruggerekend heeft: vanaf {date}.",
			period: "Periode van de rekening",
			month: "Maand",
			year: "Jaar",
			expected: "verwachting {month}",
			expected_cap: "Verwachting {month}",
			follows: "verwachting volgt na de eerste 3 dagen van de maand",
			ask_fixed: "Vul je vaste kosten per maand in om de verwachte rekening te zien (vastrecht en netbeheer min de vermindering energiebelasting; staat op je jaarafrekening of in je contract).",
			to_tariffs: "Naar Instellingen → Tarieven",
			leg_sofar: "tot nu {v}",
			leg_rest: "rest van de maand {v}",
			leg_fixed: "vaste kosten {v}",
			sofar_rest: "Stroom deze maand tot nu {sofar} · rest van de maand {rest}",
			without_battery: "Zonder accu",
			without_both: "zonder accu en zon",
			worth: "De accu scheelt deze maand naar verwachting",
			worth_neg: "Zonder accu was deze maand naar verwachting goedkoper, met",
			ask_advance: "Vul je termijnbedrag in om de rekening met je voorschot te vergelijken.",
			advance_lower: "Termijnbedrag {advance} per maand → deze maand naar verwachting {diff} lager.",
			advance_higher: "Termijnbedrag {advance} per maand → deze maand naar verwachting {diff} hoger.",
			advance_only: "Termijnbedrag {advance} per maand; de vergelijking volgt met de verwachting.",
			row_sofar: "Stroom tot nu",
			row_sofar_sub: "{from} – {to}, afname − teruglevering, incl. btw",
			row_sofar_today: "vandaag, afname − teruglevering, incl. btw",
			row_rest: "Rest van de maand",
			row_rest_sub: "nog {n} dagen × gem. {mean} per dag (laatste {days} dagen)",
			row_rest_none: "nog geen volledige dag om op te schatten",
			row_fixed: "Vaste kosten",
			row_fixed_sub: "vastrecht en netbeheer − vermindering energiebelasting",
			row_capacity: "Capaciteitstarief",
			row_capacity_sub: "gemiddelde maandpiek {kw} kW, incl. btw",
			row_fixed_year: "uit het logboek, per dag",
			not_filled: "niet ingevuld",
			row_kwh: "Afgenomen / teruggeleverd tot nu",
			row_kwh_sub: "van het net",
			year_incl: "tot nu, incl. vaste kosten",
			no_year_expect: "Geen jaarverwachting: per seizoen verschilt het verbruik te veel om uit een paar maanden een jaar te schatten.",
			row_energy: "Stroom",
			total: "Totaal"
		},
		sp: {
			title: "Klein vermogen",
			intro: "ZEPHYR test in ongeveer 10 minuten of je set kleine vermogens haalt (150 W tot 30 W leveren, 100 en 50 W laden). Zet eerst je andere regelaar uit. Er gaat even stroom uit en in de accu; de kosten zijn verwaarloosbaar. Doe de meting als het verbruik in huis rustig is: geen vaatwasser, wasmachine, oven of 3D-printer aan. Springt het verbruik meer dan 200 W, dan doet ZEPHYR die stap opnieuw (hooguit twee keer) en stopt daarna.",
			start: "Meting starten",
			again: "Opnieuw meten",
			cost: "± 10 min · 1 schrijfactie naar het flashgeheugen",
			stop: "Stop",
			step: "Stap {n} van {of}",
			live: "Gevraagd {asked}, gehaald {got}",
			pause: "Even op 0 W tussen twee stappen…",
			deliver_w: "{w} W leveren",
			charge_w: "{w} W laden",
			refused: "De meting kan nu niet starten:",
			why: {
				live: "Meten kan alleen in de schaduwmodus. Zet ZEPHYR op Schaduw, start de meting (± 10 min) en zet hem daarna terug op Actief.",
				set_error: "De set meldt een fout.",
				soc: "Accu moet tussen 30 en 80 % staan (nu {v} %).",
				solar: "Er komt zon binnen op de set; meet na zonsondergang.",
				low_use: "Het verbruik is te laag ({v} W); er zou teruggeleverd worden. Probeer het als er meer aan staat.",
				p1: "De netmeter meldt niet.",
				foreign: "Er stuurt nog iets anders de set aan. Zet dat eerst uit (Zendure-app/HEMS of een automatisering).",
				busy: "Er loopt al een test.",
				flash: "Te veel schrijfacties naar het flashgeheugen het afgelopen uur; probeer later.",
				no_sets: "Er is geen set online.",
				offline: "Een set is offline.",
				fault: "De set meldt een fout."
			},
			last: "Laatste meting · {when}",
			done: "klaar",
			aborted: {
				foreign: "afgebroken: andere regelaar",
				p1: "afgebroken: netmeter meldde niet",
				jump: "afgebroken: verbruik sprong",
				soc: "afgebroken: accu te vol of te leeg",
				set_error: "afgebroken: fout van de set",
				restart: "afgebroken: herstart",
				stop: "gestopt",
				offline: "afgebroken: set offline",
				error: "afgebroken: fout"
			},
			col_asked: "Gevraagd",
			col_got: "Gehaald",
			col_ok: "Stabiel",
			col_eff: "Rendement",
			yes: "ja",
			no: "nee",
			proposal: "Voorstel:",
			prop_deliver: "leveren vanaf {w} W",
			prop_deliver_none: "leveren: geen lage stap gehaald",
			prop_charge: "laden vanaf {w} W",
			prop_charge_none: "laden: geen lage stap gehaald",
			no_proposal: "Geen voorstel: geen enkele lage stap was stabiel genoeg.",
			passive: "Tijdens normaal gebruik",
			passive_intro: "Telkens als er een kleine limiet staat (ook van een andere regelaar), telt ZEPHYR of de set die haalt. Laatste 30 dagen.",
			dir: {
				deliver: "Leveren",
				charge: "Laden"
			},
			band_cell: "{n}× · {pct} % gehaald",
			col_band: "Band",
			left_step: "nog {t}",
			left_total: "totaal nog {t}",
			pause_short: "pauze op 0 W",
			aborted_jump: "afgebroken: verbruik sprong ({before} → {after} W na {at} s)",
			prop_partial: "(lager niet getest).",
			redone: "{n}× een stap opnieuw gedaan na een sprong in het verbruik.",
			per_set: "per set: {values}",
			not_started: "set {n} start niet bij {w} W",
			by_set_meter: "gecontroleerd met de meter van de set"
		},
		card: {
			now: "Nu",
			tomorrow_at: "na 13:00",
			not_loaded: "ZEPHYR is niet geladen.",
			sets_title: "Accu",
			sets_sub: "{sets} sets · {packs} accu's · {kwh} kWh",
			delivering: "leveren",
			charging: "laden",
			idle: "stil",
			cycles: "Cycli",
			cycles_n: "{n} cycli",
			offline: "Offline",
			pack: "Accu {n}",
			name_prices: "ZEPHYR prijzen en plan",
			desc_prices: "Prijzen, plan en accu-lading, zoals in het ZEPHYR-paneel.",
			name_sets: "ZEPHYR sets",
			desc_sets: "Vermogen, lading per accu en cycli per set.",
			opt: {
				title: "Titel (leeg = standaard)",
				period: "Periode",
				lane: "Strook met acties",
				height: "Hoogte van de grafiek",
				packs: "Accu's per set",
				buttons: "Knoppen vandaag/morgen/48 uur",
				group_content: "Inhoud",
				group_look: "Weergave",
				labels: "Labels in de grafiek (hoogste, laagste, dag)",
				now_marker: "Markering nu",
				axis: "Prijzen links",
				soc: "SOC-lijn",
				summary: "Samenvatting boven de grafiek",
				legend: "Legenda",
				colors: "Kleuren van de balken",
				colors_price: "Prijs (laag, normaal, hoog)",
				colors_action: "Geplande actie",
				colors_mono: "Eén kleur",
				compact: "Compact (alleen de grafiek, zonder labels, prijzen, samenvatting, legenda en SOC-lijn)",
				next: "Volgende stap van het plan",
				tap: "Bij klikken",
				tap_expand: "Uitvergroten",
				tap_panel: "Naar het ZEPHYR-paneel",
				tap_none: "Niets",
				hide_zero: "Rijen met 0 W verbergen",
				note: "Melding onderaan (bijv. airco)",
				sell: "Terugleverprijs",
				sell_split: "In de staaf (onderste deel)",
				sell_line: "Als lijn",
				sell_off: "Niet tonen"
			},
			prices_short: "Prijzen",
			now_short: "nu",
			today_short: "vandaag",
			tomorrow_short: "morgen",
			sets_sub_1: "1 set · {packs} accu's · {kwh} kWh",
			state_del: "Leveren",
			state_chg: "Laden",
			state_idle: "Stil",
			ov_use: "Verbruik",
			ov_sun: "Zon",
			ov_battery: "Accu",
			ov_grid: "Net",
			ov_sun_rest: "nog {kwh} verwacht",
			ov_import: "afname",
			ov_export: "teruglevering",
			ov_sets: "{n} sets",
			ov_empty_at: "leeg ± {time}",
			ov_full_at: "vol ± {time}",
			ov_next: "Volgende stap",
			ov_price_now: "stroom nu {price}",
			ov_act_charge: "laden",
			ov_act_hold: "vasthouden",
			ov_act_deliver: "leveren",
			ov_act_export: "terugleveren",
			ov_act_hold_export: "vasthouden voor terugleveren",
			x_close: "Sluiten",
			x_est: "(verw.)",
			x_until: "tot {time}",
			x_at: "om {time}",
			x_low_today: "Laagste vandaag",
			x_high_today: "Hoogste vandaag",
			x_avg_today: "Gemiddeld vandaag",
			x_avg_tomorrow: "morgen {price}",
			x_tomorrow_at: "morgen na 13:00",
			x_spread: "Prijsverschil",
			x_pays_from: "laden loont vanaf {price}",
			x_cheapest: "Goedkoopste uren",
			x_dearest: "Duurste uren",
			x_battery_does: "Wat de accu doet",
			x_no_blocks: "Geen acties gepland",
			x_prices_title: "Stroomprijzen",
			x_prices_note: "Prijzen per kwartier, all-in.",
			x_prices_note_known: "Prijzen per kwartier, all-in. Morgen bekend sinds {time}.",
			x_open_plan: "Open het plan",
			x_charge: "Lading",
			x_power: "Vermogen",
			x_empty: "Leeg",
			x_full: "Vol",
			x_at_this_power: "bij dit vermogen",
			x_eff: "Rendement",
			x_eff_week: "deze week",
			x_eff_meter: "deze week, meter",
			x_kwh_of: "{kwh} kWh van {cap}",
			x_limits: "Grenzen",
			x_limits_w: "laden {charge} · leveren {deliver}",
			x_days_of: "({n} van 7 dagen)",
			x_last_full: "Laatst vol",
			x_temp: "Temperatuur",
			x_yesterday: "gisteren",
			x_eff_grey: "Rendement in grijs: nog te weinig dagen gemeten.",
			x_open_sets: "Open de sets",
			x_soc_title: "Lading, vandaag en morgen",
			x_max: "max. {pct}",
			x_min: "min. {pct}",
			x_measured: "gemeten",
			x_planned: "plan"
		},
		fq: {
			title: "Prijsvoorspelling",
			ahead: "Dagen vooruit",
			day: "Dag {n}",
			sub: "Per bron, dag {n} vooruit, over de laatste 14 dagen. Groen = beter.",
			rank_corr: "Volgorde (rangcorrelatie)",
			cheap_hit: "8 goedkoopste kwartieren geraakt",
			dear_hit: "8 duurste kwartieren geraakt",
			level_bias: "Niveau (gemiddelde afwijking)",
			mean_error: "Gemiddelde fout",
			mean_error_anchored: "Fout na bijstellen",
			band: "Binnen de band (ruw → geijkt)",
			choice: "Keuze:",
			advice: "{name} is beter ({why}). ZEPHYR wisselt niet zelf.",
			no_advice: "nog geen advies, {n} van de {of} dagen met beide bronnen.",
			anchor_hint: "Is de fout na bijstellen voor dag 1 en 2 lager, zet dan in Instellingen → Bronnen het bijstellen aan.",
			offset: "{name} ligt elk kwartier ± {amount} {dir}: lijkt op {part}. Er staat een melding in Home Assistant.",
			too_high: "te hoog",
			too_low: "te laag",
			part: {
				energy_tax_incl_vat: "de energiebelasting incl. btw",
				energy_tax: "de energiebelasting",
				vat_on_market: "de btw over de marktprijs"
			},
			why: {
				suspect_offset: "de ander heeft een vaste afwijking",
				rank_corr: "betere volgorde",
				level_bias: "beter niveau",
				mean_error: "kleinere fout"
			},
			in_plan: "In het plan:",
			in_plan_none: "geen voorspelling"
		},
		meter: {
			title: "Meter (optioneel)",
			on: "aan",
			intro: "Een stekker- of tussenmeter vóór deze set, zoals een HomeWizard Energy Socket. Dan rekent ZEPHYR het rendement uit wat er echt aan het stopcontact in en uit gaat, inclusief stand-by.",
			power: "Vermogen",
			mode_none: "Geen",
			mode_signed: "Eén sensor",
			mode_split: "Twee sensoren",
			power_entity: "Vermogenssensor",
			power_in: "Vermogen laden (≥ 0)",
			power_out: "Vermogen leveren (≥ 0)",
			invert_label: "Teken omdraaien (de meter telt leveren als positief)",
			energy_in: "Energie in (laden)",
			energy_out: "Energie uit (leveren)",
			choose: "Kies een sensor",
			none: "Geen",
			check: {
				save_first: "Sla eerst op om te controleren.",
				power_ok: "Klopt met de set: meter {meter}, set {set} ({pct} %).",
				power_idle: "De set laadt of levert nu niet: nog niets te vergelijken (meter {meter}).",
				power_sign: "Teken omgekeerd? Meter {meter}, set {set}. Zet Teken omdraaien aan.",
				power_mismatch: "Wijkt al 10 minuten af: meter {meter}, set {set} ({pct} %).",
				power_unit: "Geen vermogen in W of kW.",
				power_state_class: "Geen meetwaarde (state_class measurement).",
				power_unavailable: "Niet beschikbaar.",
				energy_ok: "kWh, oplopend totaal · historie sinds {since}",
				energy_ok_looking: "kWh, oplopend totaal · historie wordt opgezocht…",
				energy_unit: "Geen energie in kWh of Wh.",
				energy_state_class: "Geen oplopend totaal (state_class total_increasing).",
				energy_unavailable: "Niet beschikbaar.",
				power_sign_off: "Teken omgekeerd? Meter {meter}, set {set}. Zet Teken omdraaien uit."
			}
		},
		reserve: {
			title: "Reservering",
			close: "Sluiten",
			help: "Laadt de auto op een vast moment (gepland vanuit de auto of de laadpaal)? Vul het hier in, dan plant ZEPHYR de accu eromheen.",
			from: "Van",
			to: "Tot",
			power: "Vermogen",
			measured: "hoogst gemeten: {w}",
			battery: "De accu in deze tijd",
			battery_free: "Vrij",
			battery_no_charge: "Niet uit het net laden",
			battery_hold: "Vasthouden",
			battery_limit: "Beperken tot … W",
			hold_hint: "Zonder meter op de laadpaal ziet ZEPHYR de auto als huisverbruik: kies dan Vasthouden, anders kan de accu de auto voeden.",
			conflict: "Boven de netgrens van {start} tot {end}: de auto en het huis samen komen boven de maximale netafname.",
			save: "Opslaan",
			clear: "Wissen",
			tile_add: "+ reservering",
			tile_on: "gereserveerd {from}–{to}",
			err_block_order: "Het einde ligt vóór het begin.",
			err_deadline_past: "Deze tijd is al voorbij.",
			err_battery_limit_value: "Vul bij Beperken een vermogen in.",
			open: "Reservering…",
			planned: "Gepland {from}–{to} ({kwh}, {cost}).",
			battery_now: "De accu in deze tijd: {battery}.",
			cheaper: "Goedkoper: {from}–{to} ({cost}, {saving} minder)",
			cheaper_solar: ", waarvan {kwh} zon",
			take: "Overnemen",
			conflict_w: "{start}–{end} samen met het huis {w} boven de netgrens.",
			tile_conflict: "Botst met de netgrens",
			tile_cheaper: "{saving} goedkoper mogelijk",
			limit_total: "alle sets samen",
			limit_per_set: "per set",
			limit_per_set_hint: "per set, ±{a} A op de fase van de set",
			limit_now_set: "max. {w} per set",
			limit_now_total: "max. {w} voor alle sets samen",
			shifted_one: "1 dag mee geschoven",
			shifted: "{n} dagen mee geschoven"
		},
		consumers: {
			intro: "Alles met een eigen meter: apparaten, airco's, de laadpaal, de boiler.",
			add: "Toevoegen",
			pick_kind: "Kies de soort",
			by_control: "via ZEPHYR Control",
			kinds: {
				dishwasher: "Vaatwasser",
				washer: "Wasmachine",
				dryer_condenser: "Condensdroger",
				boiler_electric: "Elektrische boiler",
				boiler_heatpump: "Warmtepompboiler",
				airco: "Airco",
				heat_pump: "Warmtepomp",
				ev: "Laadpaal",
				quooker: "Quooker",
				other: "Anders",
				dryer_heat_pump: "Warmtepompdroger"
			},
			name: "Naam",
			kind: "Soort",
			climate: "Klimaat",
			how: "Hoe",
			when: "Wanneer",
			block_plan: "Plannen",
			block_battery: "Uit de accu",
			block_forecast: "Voorspellen",
			block_grid: "Net",
			plan_mode: {
				none: "Niet plannen",
				run: "Per beurt",
				energy: "kWh per dag",
				external: "Extern"
			},
			time_mode: {
				ready: "Klaar om",
				start: "Starten om",
				cheapest: "Zo goedkoop mogelijk"
			},
			time_hint: {
				ready: "ZEPHYR kiest de goedkoopste start waarmee hij op tijd klaar is.",
				start: "Een vaste starttijd: ZEPHYR rekent ermee, maar kiest zelf niets.",
				cheapest: "ZEPHYR kiest de goedkoopste start binnen 24 uur.",
				window: "ZEPHYR kiest de goedkoopste start tussen {from} en {time}, ook over middernacht. Plan je eerder, dan wacht hij tot {from}."
			},
			energy_when: {
				cheapest: "Goedkoopste uren per dag",
				ready: "Warm om …"
			},
			energy_hint: {
				cheapest: "ZEPHYR geeft stroom in de goedkoopste uren; de thermostaat bepaalt zelf of hij verwarmt.",
				ready: "Het water moet op deze tijden warm zijn; de energie per dag wordt over de tijden verdeeld."
			},
			add_time: "tijd",
			kwh_per_day: "Per dag",
			power: "Vermogen",
			learned_value: "geleerd: {v}",
			interruptible: "Mag onderbroken worden",
			after_washer: "Na de was van",
			not_after: "geen",
			switch: "Schakelaar",
			switch_by_zephyr: "ZEPHYR schakelt de stekker",
			switch_warn: "ZEPHYR schakelt {entity} zelf aan en uit volgens het plan. Zet een andere automatisering voor dit apparaat uit, anders schakelen ze door elkaar.",
			switch_off_run: "Uit: alleen startadvies. Aan: ZEPHYR zet de stekker aan op het geplande moment.",
			switch_off_energy: "Uit: alleen advies en de entiteiten voor een eigen automatisering.",
			not_from_battery: "Niet uit de accu",
			from_battery: "Uit de accu",
			per_mode: "niet bij {modes}",
			not_battery_at: "Niet uit de accu bij",
			modes: {
				heat: "Verwarmen",
				cool: "Koelen",
				dry: "Drogen",
				fan_only: "Ventileren",
				heat_cool: "Verwarmen/koelen",
				auto: "Automatisch"
			},
			no_mode_hint: "Geen stand gekozen: de airco mag altijd uit de accu (hij telt dan mee in het huis).",
			forecast: {
				learn: "Leren",
				outdoor: "Buitentemperatuur",
				irregular: "Niet voorspellen"
			},
			learn_days: "leren · {n} dagen",
			heating_limit: "Stookgrens",
			irregular_needs: "Niet voorspellen kan alleen samen met Niet uit de accu.",
			sets_breaker: "Op de automaat van de sets",
			breaker: {
				none: "Nee",
				L1: "L1",
				L2: "L2",
				L3: "L3",
				all: "3 fasen"
			},
			breaker_sum: {
				none: "niet op de automaat van de sets",
				on: "op de automaat ({phase})"
			},
			breaker_needs: "Heeft een vermogensmeter nodig.",
			needs_hint: "{choice} heeft {what} nodig.",
			need: {
				power_meter: "een vermogensmeter",
				energy_meter: "een energiemeter",
				climate_entity: "een klimaatentiteit",
				weather: "een weerentiteit"
			},
			chip_run_ready: "Per beurt · klaar om {time}",
			chip_run_start: "Per beurt · start {time}",
			chip_run_cheapest: "Per beurt · zo goedkoop mogelijk",
			chip_energy_cheapest: "Goedkoopste uren",
			chip_energy_ready: "Warm om {time}",
			chip_external: "Extern",
			chip_not_battery: "Niet uit de accu",
			chip_modes: "Niet uit de accu: per stand",
			chip_outdoor: "Buitentemperatuur",
			chip_irregular: "Onregelmatig",
			chip_breaker: "Op de automaat",
			chip_switch: "ZEPHYR schakelt",
			take_defaults: "De standaard van {kind} overnemen?",
			take: "Ja, overnemen",
			keep: "Nee, laten staan",
			learned_lost: "Wat ZEPHYR van {name} geleerd heeft ({what}), begint opnieuw.",
			lost_runs: "{n} programma's",
			lost_days: "{n} dagen",
			save: "Opslaan",
			cancel: "Annuleren",
			remove: "Verwijderen",
			remove_confirm: "{name} verwijderen?",
			err: {
				needs_meter: "Deze keuze heeft een meter nodig.",
				owned_by_control: "Deze verbruiker hoort bij ZEPHYR Control; verwijder hem daar.",
				invalid: "Een veld klopt niet ({field}).",
				not_found: "Niet gevonden: {field}.",
				not_for_kind: "Dit kan niet bij deze soort.",
				merged: "Al samengevoegd.",
				not_duplicate: "Deze twee hebben niet dezelfde meter."
			},
			power_meter: "Vermogensmeter",
			energy_meter: "Energieteller",
			floor: "Plek in het plaatje",
			floor_auto: "automatisch",
			outside: "Buiten",
			duplicate: "{name} staat twee keer in de lijst, met dezelfde meter. Samenvoegen?",
			duplicate_hint: "Er blijft één verbruiker over: per beurt gepland (met startadvies), met de keuzes van {other}, zoals Niet uit de accu. Wat ZEPHYR van allebei geleerd heeft, blijft.",
			merge: "Samenvoegen",
			remove_merged: "{name} wordt helemaal verwijderd, ook de samengevoegde meter.",
			merged_meter: "Samengevoegd: deze verbruiker heeft ook de meter van de andere. Verwijderen haalt beide weg.",
			groups: {
				white: "Witgoed",
				climate: "Verwarmen en koelen",
				water: "Warm water",
				ev: "Laadpaal",
				other: "Overig"
			},
			order: "Volgorde",
			order_done: "Klaar",
			order_hint: "Sleep een verbruiker binnen zijn groep, of gebruik de pijltjes. Met de pijltjes bij een kopje verplaats je de hele groep.",
			up: "omhoog",
			down: "omlaag",
			no_meter: "Geen meter",
			pick_meter: "Zoek op naam of id…",
			no_hits: "Niets gevonden. Probeer Alle sensoren tonen.",
			all_sensors: "Alle sensoren tonen",
			fitting_sensors: "Alleen passende sensoren",
			reloading: "ZEPHYR start opnieuw…",
			meter_kind: {
				power: "Vermogensmeter",
				energy: "Energieteller",
				voltage: "Spanning",
				climate: "Klimaatentiteit",
				switch: "Schakelaar",
				duration: "Duursensor"
			},
			meter: "Meter",
			not_counted: "Telt niet mee: {name} meet hetzelfde.",
			not_counted_long: "{name} meet hetzelfde apparaat. ZEPHYR telt die mee en deze niet, zodat het verbruik niet dubbel telt. Is dit dubbel, verwijder er dan één.",
			control_note: "Hoort bij ZEPHYR Control: aanpassen of verwijderen doe je daar.",
			control_gone_note: "Hoort bij ZEPHYR Control, maar ZEPHYR Control is niet geladen. Gebruik je het niet meer, dan kun je hem hier toch verwijderen.",
			remove_anyway: "Toch verwijderen",
			remove_anyway_confirm: "{name} hoort bij ZEPHYR Control. Toch verwijderen? Zet je Control later weer aan, dan kan Control hem opnieuw aanmelden.",
			not_before: "Niet vóór",
			not_before_on: "vroegste start",
			chip_run_window: "Per beurt · {from}–{time}",
			gone: "{what} niet gevonden in Home Assistant: kies een andere sensor, of verwijder de verbruiker.",
			gone_one: "Deze sensor bestaat niet (meer) in Home Assistant.",
			run_kwh: "kWh per programma",
			run_minutes: "Duur",
			minutes: "min",
			run_default: "{v} (standaard)",
			run_profile_hint: "Zonder meter plant ZEPHYR met deze waarden. Leeg = de standaard van de soort. Het programma start op de geplande tijd: zet een uitgestelde start in de app van het apparaat, of laat ZEPHYR Control hem starten.",
			run_profile_hint_learn: "ZEPHYR leert het programma van de meter. Tot die tijd plant hij met deze waarden; leeg = de standaard van de soort.",
			chip_profile_learned: "Programma geleerd",
			chip_profile_filled: "Programma ingevuld",
			chip_profile_default: "Programma standaard",
			extra_power: "Extra vermogensmeter",
			extra_power_add: "extra vermogensmeter",
			extra_power_remove: "Deze meter weghalen",
			extra_power_help: "Bijvoorbeeld een bijverwarmer naast de compressor. ZEPHYR telt ze op. Alleen sensoren in W of kW.",
			extra_power_err: {
				in_use: "Deze sensor hoort al bij een andere verbruiker.",
				not_power: "Kies een sensor in W of kW.",
				not_found: "Deze sensor bestaat niet (meer) in Home Assistant."
			},
			duration_entity: "Duur uit entiteit",
			duration_entity_hint: "Optioneel. Een sensor met de duur van het gekozen programma, of het tijdstip waarop het klaar is (bijv. van Home Connect). ZEPHYR leest hem bij het inplannen; kies dus eerst het programma. Zonder waarde: wat ZEPHYR geleerd heeft."
		},
		elsewhere: {
			title: "Ook in andere integraties",
			sub: "Live kan alleen als een andere integratie de sets niet aanstuurt. Stuurt er toch iets, dan gaat ZEPHYR terug naar de schaduwmodus.",
			set_1: "set {sets}",
			set_n: "set {sets}",
			Set_1: "Set {sets}",
			Set_n: "Set {sets}",
			state: {
				blocks: "blokkeert live",
				acked: "leest alleen (bevestigd)",
				auto: "leest alleen (Operation staat uit)"
			},
			confirm: "{name} leest alleen",
			withdraw: "Bevestiging intrekken",
			cancel: "Annuleren",
			ask_title: "{name} leest alleen?",
			ask_text: "{sets} {verb} ook in {name}. Bevestig dit alleen als {name} niet naar de sets stuurt, bijvoorbeeld omdat het op stand-by staat.",
			ask_watch: "ZEPHYR blijft opletten: stuurt {name} toch iets naar een set, dan gaat ZEPHYR terug naar de schaduwmodus en vervalt deze bevestiging.",
			ask_yes: "Ja, {name} leest alleen",
			blocker: "{sets} {verb} ook in {name}.",
			verb_1: "staat",
			verb_n: "staan",
			withdrawn_live: "{name} blokkeert live weer; ZEPHYR gaat naar de schaduwmodus."
		},
		ws_errors: {
			set_min_above_general: "Het eigen minimum van een set moet boven het algemene minimum van {general} % liggen.",
			set_max_range: "Het eigen maximum van een set moet onder het algemene maximum van {general} % liggen en minstens {bottom} % zijn.",
			set_one_in_use: "Minstens één set blijft in gebruik.",
			appliance_name_empty: "Geef het apparaat een naam.",
			appliance_name_long: "De naam {name} is te lang (maximaal 40 tekens).",
			appliance_name_taken: "De naam {name} is al in gebruik.",
			offgrid_shadow: "ZEPHYR schrijft niets in de schaduwmodus.",
			offgrid_not_supported: "Deze set heeft geen off-grid-stopcontact, of is niet bereikbaar.",
			offgrid_flash_limit: "De flashlimiet van de set is bereikt; het stopcontact is niet geschakeld. Probeer het later opnieuw.",
			offgrid_not_sent: "De set nam de opdracht niet aan; het stopcontact is niet geschakeld.",
			charge_max_shadow: "ZEPHYR schrijft niets in de schaduwmodus.",
			charge_max_not_supported: "De set is niet bereikbaar, of het maximum van dit model is niet bekend.",
			charge_max_too_high: "Dat is hoger dan dit model aankan.",
			charge_max_flash_limit: "De flashlimiet van de set is bereikt; de grens is niet aangepast. Probeer het later opnieuw.",
			charge_max_not_sent: "De set nam de opdracht niet aan; de grens is niet aangepast."
		}
	},
	en: et
};
function nt(e) {
	return e?.toLowerCase().startsWith("nl") ? "nl" : "en";
}
function P(e, t, n = {}) {
	let r = (e) => {
		let n = e;
		for (let e of t.split(".")) {
			if (typeof n != "object" || !n) return;
			n = n[e];
		}
		return typeof n == "string" ? n : void 0;
	};
	return (r(tt[e]) ?? r(tt.en) ?? it(t)).replace(/\{(\w+)\}/g, (e, t) => t in n ? String(n[t]) : e);
}
var rt = /* @__PURE__ */ new Set();
function it(e) {
	rt.has(e) || (rt.add(e), console.warn(`ZEPHYR: no text for ${e} (panel older than ZEPHYR?)`));
	let t = /^settings\.fields\.([^.]+)\.(\w+)$/.exec(e);
	return t ? t[2] === "label" ? t[1].replace(/_/g, " ") : "" : e;
}
// src/plan.ts
function at(e, t, n = []) {
	if (!e.length || !(t.length || n.length)) return [];
	let r = ot(e, t, !1, 0), i = r.length ? Math.max(...r.map((e) => e.row)) + 1 : 0;
	return [...r, ...ot(e, n, !0, i)];
}
function ot(e, t, n, r) {
	if (!t.length) return [];
	let i = new Date(e[0].start).getTime(), a = e.length, o = 9e5, s = [], c = [], l = t.flatMap((e) => {
		let t = (e.blocks?.length ? e.blocks : [e]).map((t) => ({
			b: e,
			start: t.start,
			end: t.end
		})).sort((e, t) => Date.parse(e.start) - Date.parse(t.start)), n = [];
		for (let e of t) {
			let t = n[n.length - 1];
			t && Date.parse(e.start) <= Date.parse(t.end) ? Date.parse(e.end) > Date.parse(t.end) && (t.end = e.end) : n.push({ ...e });
		}
		return n;
	}), u = /* @__PURE__ */ new Set();
	for (let { b: e, start: t, end: d } of l.sort((e, t) => Date.parse(e.start) - Date.parse(t.start))) {
		let l = (new Date(t).getTime() - i) / o, f = (new Date(d).getTime() - i) / o;
		if (f <= 0 || l >= a) continue;
		let p = Math.max(0, l), m = Math.min(a, f), h = c.findIndex((e) => e <= p);
		h < 0 && (h = c.length), c[h] = m, s.push({
			block: e,
			own: n,
			left: p,
			width: m - p,
			row: r + h,
			label: !u.has(e)
		}), u.add(e);
	}
	return s;
}
function st(e, t) {
	let n = new Date(e.start).getTime();
	return t.filter((e) => (e.blocks?.length ? e.blocks : [e]).some((e) => new Date(e.start).getTime() <= n && n < new Date(e.end).getTime()));
}
function ct(e, t) {
	if (!e.length || !t?.length) return e;
	let n = new Date(e[e.length - 1].start).getTime(), r = t.filter((e) => new Date(e.start).getTime() > n).map((e) => ({
		start: e.start,
		past: !1,
		market: e.market,
		buy: e.buy,
		sell: null,
		action: null,
		soc: null,
		solar: null,
		load: null,
		indicative: !0,
		forecast_only: !0
	}));
	return r.length ? [...e, ...r] : e;
}
function lt(e, t) {
	return Math.max(0, Math.min(100, (e - t.lo) / (t.hi - t.lo) * 100));
}
function ut(e, t, n) {
	if (!t?.length) return [];
	let r = new Map(t.map((e) => [new Date(e.start).getTime(), e])), i = [], a = [], o = () => {
		if (a.length) {
			let e = (e) => (100 - lt(e, n)).toFixed(2), t = a.map(({ i: t, f: n }) => `${t + .5},${e(n.buy)}`).join(" "), r = a.map(({ i: t, f: n }) => `${t + .5},${e(n.buy_high)}`), o = a.map(({ i: t, f: n }) => `${t + .5},${e(n.buy_low)}`).reverse();
			i.push({
				line: t,
				band: [...r, ...o].join(" ")
			});
		}
		a = [];
	};
	return e.forEach((e, t) => {
		let n = r.get(new Date(e.start).getTime());
		n ? a.push({
			i: t,
			f: n
		}) : o();
	}), o(), i;
}
function dt(e) {
	return e.mode === "use" ? "fc_used" : e.compare?.first_action_differs ? "fc_would" : "fc_info";
}
function ft(e, t, n) {
	if (!e?.length) return [];
	let r = new Set(t.map((e) => F(e.start, n))), i = /* @__PURE__ */ new Map();
	for (let t of e) {
		let e = F(t.start, n);
		r.has(e) || i.set(e, [...i.get(e) ?? [], t]);
	}
	return [...i.entries()].map(([e, t]) => ({
		day: e,
		avg: t.reduce((e, t) => e + t.buy, 0) / t.length,
		max: t.reduce((e, t) => t.buy > e.buy ? t : e),
		min: t.reduce((e, t) => t.buy < e.buy ? t : e)
	}));
}
var pt = /* @__PURE__ */ new Map(), F = (e, t) => {
	let n = `${t}|${e}`, i = pt.get(n);
	return i === void 0 && (pt.size > 5e3 && pt.clear(), i = r("en-CA", {
		year: "numeric",
		month: "2-digit",
		day: "2-digit",
		timeZone: t
	}).format(new Date(e)), pt.set(n, i)), i;
};
function I(e, t) {
	let n = [];
	for (let r of e) {
		let e = F(r.start, t);
		n[n.length - 1] !== e && n.push(e);
	}
	return n;
}
function mt(e, t, n) {
	if (t === "all") return e;
	if (t === "both") {
		let t = new Set(I(e, n).slice(0, 2));
		return e.filter((e) => t.has(F(e.start, n)));
	}
	let r = I(e, n)[t === "today" ? 0 : 1];
	return r ? e.filter((e) => F(e.start, n) === r) : [];
}
function L(e, t, n) {
	let r = I(e, n)[t];
	return r ? e.filter((e) => F(e.start, n) === r) : [];
}
function R(e) {
	let t = e.filter((e) => e.buy !== null && !e.indicative);
	if (!t.length) return null;
	let n = t[0], r = t[0], i = 0;
	for (let e of t) {
		let t = e.buy;
		t < n.buy && (n = e), t > r.buy && (r = e), i += t;
	}
	return {
		min: n,
		max: r,
		avg: i / t.length
	};
}
function z(e, t = Date.now()) {
	let n = e.findIndex((e) => !e.past);
	if (n !== 0) return n;
	let r = new Date(e[0].start).getTime();
	return t >= r && t < r + 9e5 ? 0 : -1;
}
function ht(e) {
	let t = [];
	return e.forEach((e, n) => {
		let r = t[t.length - 1], i = e.empty && !e.past ? "empty" : e.action;
		r && r.action === i && r.past === e.past ? r.count += 1 : t.push({
			action: i,
			past: e.past,
			from: n,
			count: 1
		});
	}), t;
}
function gt(e) {
	let t = e.flatMap((e) => [e.buy, e.sell !== null && e.sell < 0 ? e.sell : null]).filter((e) => e !== null);
	if (!t.length) return {
		lo: 0,
		hi: .4
	};
	let n = Math.min(0, Math.floor(Math.min(...t) * 20) / 20);
	return {
		lo: n,
		hi: Math.max(n + .05, Math.ceil(Math.max(...t) * 20) / 20)
	};
}
function _t(e, t) {
	let n = t.hi - t.lo, r = Math.min(e, 0), i = Math.max(e, 0);
	return {
		bottom: (r - t.lo) / n * 100,
		height: Math.max((i - r) / n * 100, .8)
	};
}
function vt(e, t, n) {
	let i = r("en-GB", {
		hour: "2-digit",
		minute: "2-digit",
		hour12: !1,
		timeZone: n
	}), a = [];
	return e.forEach((e, n) => {
		let [r, o] = i.format(new Date(e.start)).split(":").map(Number);
		o === 0 && r % t === 0 && a.push(n);
	}), a;
}
function yt(e, t) {
	let n = z(e), r = [];
	if (n >= 0 && t !== null) r.push(`${n},${(100 - t).toFixed(1)}`);
	else if (n < 0) {
		let t = e.find((e) => !e.past && e.soc !== null);
		t && t.soc !== null && r.push(`0,${(100 - t.soc).toFixed(1)}`);
	}
	return e.forEach((e, t) => {
		!e.past && e.soc !== null && r.push(`${t + 1},${(100 - e.soc).toFixed(1)}`);
	}), r.join(" ");
}
function bt(e, t) {
	let n = z(e), r = [], i = [];
	return e.forEach((e, t) => {
		e.past && (e.soc === null ? (i.length && r.push(i), i = []) : i.push(`${t + 1},${(100 - e.soc).toFixed(1)}`));
	}), i.length && (n >= 0 && t !== null && i[i.length - 1].startsWith(`${n},`) && i.push(`${n},${(100 - t).toFixed(1)}`), r.push(i)), r.filter((e) => e.length > 1).map((e) => e.join(" "));
}
function xt(e) {
	if (!e.some((e) => e.solar !== null)) return null;
	let t = Math.max(.05, ...e.map((e) => e.solar ?? 0));
	return e.map((e) => {
		let n = e.solar ?? 0, r = (e.load ?? 0) + (e.excluded ?? 0) + (e.appliances ?? 0);
		return {
			height: n > 0 ? Math.round(n / t * 1e3) / 10 : 0,
			past: e.past,
			over: n > 0 && e.load !== null && n > r
		};
	});
}
function St(e, t) {
	return e <= .005 ? null : Math.round((t - e) / e * 100);
}
function Ct(e, t) {
	if (!e.length) return [];
	let n = new Date(e[0].start).getTime(), r = e.length, i = [], a = [];
	for (let e of [...t].sort((e, t) => e.start.localeCompare(t.start))) {
		let t = (new Date(e.start).getTime() - n) / 9e5, o = Math.max(.5, e.minutes / 15);
		if (t + o <= 0 || t >= r) continue;
		let s = Math.max(0, t), c = Math.min(r, t + o), l = a.findIndex((e) => e <= s);
		l < 0 && (l = a.length), a[l] = c, i.push({
			name: e.name,
			fixed: e.fixed,
			left: s,
			width: c - s,
			row: l
		});
	}
	return i;
}
function wt(e, t) {
	let n = e.filter((e) => !e.past && e.sell !== null && e.sell < 0);
	if (!n.length) return null;
	let r = I(e, t)[0], i = n.some((e) => F(e.start, t) === r), a = n.some((e) => F(e.start, t) !== r);
	return {
		hours: n.length / 4,
		cost: n.reduce((e, t) => e + (t.export_cost ?? 0), 0),
		when: i && a ? "both" : i ? "today" : "tomorrow"
	};
}
var Tt = .1;
function Et(e, t, n = Tt) {
	let r = /* @__PURE__ */ new Map();
	for (let n of e) {
		if (n.buy === null) continue;
		let e = F(n.start, t), i = r.get(e);
		i ? i.push(n.buy) : r.set(e, [n.buy]);
	}
	let i = new Map([...r].map(([e, t]) => [e, {
		mean: t.reduce((e, t) => e + t, 0) / t.length,
		lo: Math.min(...t),
		hi: Math.max(...t)
	}])), a = /* @__PURE__ */ new Map();
	for (let r of e) {
		if (r.buy === null) continue;
		let e = i.get(F(r.start, t));
		if (!e) continue;
		let o = Math.abs(e.mean) * n, s = e.mean - o, c = e.mean + o;
		e.mean > 0 && r.buy <= s ? a.set(r.start, {
			band: "cheap",
			k: e.lo < s ? (s - r.buy) / (s - e.lo) : 1
		}) : e.mean > 0 && r.buy >= c ? a.set(r.start, {
			band: "dear",
			k: e.hi > c ? (r.buy - c) / (e.hi - c) : 1
		}) : a.set(r.start, {
			band: "mid",
			k: 0
		});
	}
	return a;
}
var Dt = ["#65A982", "#238B57"], Ot = ["#D77979", "#C74747"];
function kt(e) {
	if (!e || e.band === "mid") return null;
	let t = e.k < .5 ? 0 : 1;
	return (e.band === "cheap" ? Dt : Ot)[t];
}
function At(e) {
	if (!e.some((e) => e.solar !== null)) return null;
	let t = 0, n = 0;
	for (let r of e) t += r.solar ?? 0, r.past || (n += r.solar ?? 0);
	return {
		total: t,
		rest: n
	};
}
function jt(e, t, n) {
	if (!e.force_charge) return null;
	let r = e.why_notes?.find((e) => e.code === "force_charge_none");
	if (r) return { key: r.cause === "full" ? "force_full" : "force_none" };
	let i = e.force_charge_at;
	if (!i) return { key: "force_on" };
	if (Date.parse(i) <= t) return { key: "force_now" };
	let a = F(new Date(t).toISOString(), n);
	return {
		key: F(i, n) === a ? "force_at" : "force_at_tomorrow",
		at: i
	};
}
function Mt(e, t, n) {
	let r = (e) => F(new Date(e).toISOString(), n), i = Date.parse(`${r(t)}T12:00:00Z`), a = Date.parse(`${r(e)}T12:00:00Z`);
	return Math.round((a - i) / 864e5);
}
function Nt(e, t) {
	return `${i(t, {
		minimumFractionDigits: 1,
		maximumFractionDigits: 1
	}).format(e * 100)} ct`;
}
function Pt(e) {
	return (e.diff - e.break_even) * e.kwh;
}
function Ft(e) {
	return e.planned_by && e.planned_by !== "manual" ? e.planned_by : null;
}
function It(e) {
	if (e.battery === "free") return null;
	if (e.battery === "limit") {
		if (e.battery_max_charge_w_per_set != null) return {
			key: "limit_per_set",
			w: e.battery_max_charge_w_per_set
		};
		if (e.battery_max_charge_w != null) return {
			key: "limit",
			w: e.battery_max_charge_w
		};
	}
	return {
		key: "waits",
		w: 0
	};
}
// src/theme.ts
var Lt = b`
  :host {
    color-scheme: light;
    --z-bg: #f4f5f2;
    --z-card: #ffffff;
    --z-border: #e1e4de;
    --z-text: #1a1e1c;
    --z-muted: #565d59;
    --z-track: #e8ebe6;
    --z-on-text: #ffffff;
    --z-charge: #1f5fc4;
    --z-deliver: #f0a04b;
    --z-hold-a: #aeb8c8;
    --z-hold-b: #eef1f6;
    --z-hold: #a7b0b8;
    --z-empty: #c9ced2;
    --z-solar-over: #b5ac5a;
    --z-export: #16917a;
    --z-import: #c62828;
    --z-solar: #f2c230;
    --z-bonus: #e6b800;
    --z-flex: #8e5fc7;
    --z-own: #c0407f;
    --z-warn-bg: #fdebd5;
    --z-warn-text: #5c3300;
    --z-info-bg: #eef3fb;
    --z-bar: #8c9792;
    --z-good-bg: #ddf2ec;
    --z-good-text: #0b5a4b;
    --z-bad-bg: #fbdcdc;
    --z-bad-text: #7a1414;
    /* House picture on Stroom: flow lines, boxes and labels (light: the ontwerpchat mock). */
    --h-sun: #f2a900;
    --h-batt: #1fb866;
    --h-grid: #e5484d;
    --h-house: #2f8cff;
    --h-ev: #8b5cf6;
    --h-exp: #e5484d;
    --h-box: #ffffff;
    --h-pill: #ffffff;
    --z-font: Inter, system-ui, -apple-system, "Segoe UI", sans-serif;
    --z-font-head: "Space Grotesk", Inter, system-ui, sans-serif;
  }
  :host([dark]) {
    color-scheme: dark;
    --z-bg: #0f1211;
    --z-card: #191d1b;
    --z-border: #2b312e;
    --z-text: #ecefec;
    --z-muted: #a4aca7;
    --z-track: #2b312e;
    --z-on-text: #0f1211;
    /* Plan colours (kleurstijl, 02-12): muted, solid; the prices stay dominant. */
    --z-charge: #668eb8;
    --z-deliver: #c18d60;
    --z-hold-a: #56607a;
    --z-hold-b: #232833;
    --z-hold: #78838c;
    --z-empty: #41494f;
    --z-export: #65a69a;
    --z-import: #ff7a7a;
    --z-solar: #c5ab59;
    --z-bonus: #ffd43b;
    --z-flex: #b18ae6;
    --z-own: #e07fae;
    --z-solar-over: #a9a16b;
    --z-warn-bg: #3a2a14;
    --z-warn-text: #f7d4a8;
    --z-info-bg: #1b2433;
    --z-bar: #858b89;
    --z-good-bg: #163b33;
    --z-good-text: #9fe3cf;
    --z-bad-bg: #3d1a1a;
    --z-bad-text: #f5b4b4;
    --h-sun: #ffcf1f;
    --h-batt: #22d3b5;
    --h-grid: #ff4d4d;
    --h-house: #2f8cff;
    --h-ev: #a86bff;
    --h-exp: #ff3b3b;
    --h-box: #202523;
    --h-pill: #191d1b;
  }
`;
function B(e) {
	switch (e) {
		case "charge": return "var(--z-charge)";
		case "deliver": return "var(--z-deliver)";
		case "export": return "var(--z-export)";
		case "hold": return "var(--z-hold)";
		case "hold_export": return "linear-gradient(var(--z-export) 0 30%, var(--z-hold) 30% 100%)";
		case "empty": return "var(--z-empty)";
		case "full": return "color-mix(in srgb, var(--z-charge) 45%, var(--z-hold))";
		default: return "var(--z-muted)";
	}
}
var Rt = "zephyr.theme", zt = "zephyr-theme";
function Bt() {
	try {
		let e = window.localStorage.getItem(Rt);
		return e === "light" || e === "dark" ? e : "auto";
	} catch {
		return "auto";
	}
}
function Vt(e) {
	let t = e.trim(), n = null, r = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(t);
	if (r) {
		let e = r[1].length === 3 ? r[1].split("").map((e) => e + e).join("") : r[1];
		n = [
			0,
			2,
			4
		].map((t) => parseInt(e.slice(t, t + 2), 16));
	} else {
		let e = /^rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)/i.exec(t);
		e && (n = [
			e[1],
			e[2],
			e[3]
		].map(Number));
	}
	if (!n || n.some((e) => Number.isNaN(e))) return null;
	let i = n.map((e) => {
		let t = Math.min(255, Math.max(0, e)) / 255;
		return t <= .04045 ? t / 12.92 : ((t + .055) / 1.055) ** 2.4;
	});
	return .2126 * i[0] + .7152 * i[1] + .0722 * i[2];
}
function Ht(e, t, n) {
	if (e !== "auto") return e === "dark";
	if (t) return !0;
	let r = Vt(n);
	return r !== null && r < .35;
}
function Ut(e, t) {
	let n = getComputedStyle(e).getPropertyValue("--primary-background-color");
	return Ht(Bt(), t, n);
}
// src/price-hours.ts
var Wt = 9e5, Gt = 36e5;
function Kt(e, t, n, r = 3) {
	let i = /* @__PURE__ */ new Map();
	for (let n of e) {
		let e = Date.parse(n.start);
		if (n.buy === null || e + Wt <= t) continue;
		let r = Math.floor(e / Gt) * Gt, a = i.get(r) ?? {
			sum: 0,
			count: 0,
			indicative: !1
		};
		a.sum += n.buy, a.count += 1, a.indicative ||= n.indicative, i.set(r, a);
	}
	let a = [...i.entries()].map(([e, t]) => ({
		start: new Date(e).toISOString(),
		end: new Date(e + Gt).toISOString(),
		price: t.sum / t.count,
		indicative: t.indicative
	}));
	return a.sort((e, t) => n === "low" ? e.price - t.price : t.price - e.price), a.slice(0, r).sort((e, t) => Date.parse(e.start) - Date.parse(t.start));
}
function qt(e, t) {
	if (t < 0 || t >= e.length) return null;
	let n = e[t].buy;
	if (n === null) return null;
	let r = t;
	for (; r + 1 < e.length && e[r + 1].buy === n;) r++;
	return new Date(Date.parse(e[r].start) + Wt).toISOString();
}
function Jt(e, t) {
	let n = t.hi - t.lo || 1, r = [], i = [];
	return e.forEach((e, a) => {
		if (e.sell === null) {
			i.length > 1 && r.push(i.join(" ")), i = [];
			return;
		}
		let o = 100 - (Math.min(t.hi, Math.max(t.lo, e.sell)) - t.lo) / n * 100;
		i.push(`${a},${o.toFixed(2)}`, `${a + 1},${o.toFixed(2)}`);
	}), i.length > 1 && r.push(i.join(" ")), r;
}
// \0@oxc-project+runtime@0.156.0/helpers/esm/decorate.js
function V(e, t, n, r) {
	var i = arguments.length, a = i < 3 ? t : r === null ? r = Object.getOwnPropertyDescriptor(t, n) : r, o;
	if (typeof Reflect == "object" && typeof Reflect.decorate == "function") a = Reflect.decorate(e, t, n, r);
	else for (var s = e.length - 1; s >= 0; s--) (o = e[s]) && (a = (i < 3 ? o(a) : i > 3 ? o(t, n, a) : o(t, n)) || a);
	return i > 3 && a && Object.defineProperty(t, n, a), a;
}
// src/prices-plan.ts
var Yt = "zephyr.period", Xt = "zephyr.sell_view";
function Zt() {
	try {
		let e = window.localStorage.getItem(Xt);
		return e === "line" || e === "off" ? e : "split";
	} catch {
		return "split";
	}
}
var Qt = null;
function $t() {
	return Qt ??= Zt(), Qt;
}
function en(e, t) {
	return e === null || t === null || e <= 0 || t <= 0 ? null : {
		value: Math.min(t, e),
		over: t >= e
	};
}
var tn = (e, t) => i(t, { maximumFractionDigits: 2 }).format(e), nn = "zephyr.exp.plan72";
function H() {
	try {
		return window.localStorage.getItem(nn) === "1";
	} catch {
		return !1;
	}
}
var rn = [
	["today", "plan.today"],
	["tomorrow", "plan.tomorrow"],
	["both", "plan.both"],
	["all", "plan.all"]
];
function an() {
	try {
		let e = window.localStorage.getItem(Yt);
		return e === "tomorrow" || e === "both" || e === "all" ? e : "today";
	} catch {
		return "today";
	}
}
function on(e) {
	let t = e.compact === !0, n = (e.height ?? 96) < 80;
	return {
		labels: t ? !1 : e.labels ?? !n,
		now: e.now_marker ?? !0,
		axis: t ? !1 : e.axis ?? !1,
		soc: t ? e.soc ?? !1 : e.soc ?? !0,
		summary: t ? !1 : e.summary ?? !0,
		legend: t ? !1 : e.legend ?? !1,
		lane: e.lane ?? !0
	};
}
function sn(e, t, n, r = 12) {
	let i = [], a = (e) => (e + .5) / t * 100;
	for (let t of e) n >= 0 && Math.abs(a(t.i) - a(n)) < r / 2 || i.some((e) => Math.abs(a(e.i) - a(t.i)) < r) || i.push(t);
	return i;
}
var U = class extends j {
	constructor(...e) {
		super(...e), this.missingMarkup = null, this.breakerNames = "", this.uiLang = "en", this.locale = "en", this.timeZone = "UTC", this.narrow = !1, this.runs = [], this.embedded = !1, this.opts = {}, this.period = an(), this.sel = null, this.fcInfo = !1, this.scrolledFor = "";
	}
	tr(e, t = {}) {
		return P(this.uiLang, e, t);
	}
	pick(e) {
		this.period = e, this.dispatchEvent(new CustomEvent("zephyr-period", {
			detail: e,
			bubbles: !0,
			composed: !0
		})), this.sel = null, this.scrolledFor = "";
		try {
			window.localStorage.setItem(Yt, e);
		} catch {}
	}
	updated(e) {
		let t = this.renderRoot.querySelector(".scroll"), n = this.visible(), r = `${this.period}|${this.view?.now ?? ""}`;
		if (!t || t.scrollWidth <= t.clientWidth || this.scrolledFor === r) return;
		this.scrolledFor = r;
		let i = z(n);
		i > 0 && (t.scrollLeft = Math.max(0, i - 8) / n.length * t.scrollWidth);
	}
	visible() {
		if (!this.view) return [];
		let e = this.shownPeriod();
		return mt(e === "all" ? this.allQuarters() : this.view.quarters, e, this.timeZone);
	}
	forecastSlots() {
		let e = this.view?.price_forecast;
		return e ? H() ? [...e.slots, ...e.tail ?? []] : e.slots : [];
	}
	allQuarters() {
		if (!this.view) return [];
		if (H()) return ct(this.view.quarters, this.forecastSlots());
		let e = I(this.view.quarters, this.timeZone).slice(0, 2);
		return this.view.quarters.filter((t) => e.includes(F(t.start, this.timeZone)));
	}
	shownPeriod() {
		return this.period === "all" && !this.hasMoreDays() ? "both" : this.period;
	}
	hasMoreDays() {
		return !!this.view && I(this.allQuarters(), this.timeZone).length > 2;
	}
	sellMode() {
		return this.embedded ? this.opts.sell ?? "split" : $t();
	}
	periods() {
		return rn.filter(([e]) => e !== "all" || this.hasMoreDays()).map(([e, t]) => e === "all" && H() ? [e, "plan.all72"] : [e, t]);
	}
	render() {
		let e = this.view;
		if (!e) return T`<section class="card">
        <div class="skeleton" aria-hidden="true"></div>
      </section>`;
		let t = this.visible(), n = L(e.quarters, 0, this.timeZone), r = L(e.quarters, 1, this.timeZone), i = R(n), a = R(r), o = z(e.quarters), c = o >= 0 ? e.quarters[o] : void 0, l = this.period === "today" ? "plan.title_today" : this.period === "tomorrow" ? "plan.title_tomorrow" : this.shownPeriod() === "all" ? H() ? "plan.title_all72" : "plan.title_all" : "plan.title_both";
		return this.embedded ? this.renderEmbedded(e, t) : T`<section class="card" aria-label=${this.tr("plan.title")}>
      <div class="head">
        <h2>
          ${this.tr("plan.title")} · ${this.tr(l)}
          ${e.price_forecast?.slots.length ? T`<button
                  type="button"
                  class=${this.fcInfo ? "info on" : "info"}
                  aria-expanded=${this.fcInfo ? "true" : "false"}
                  aria-label=${this.tr("plan.fc_info_label")}
                  @click=${() => this.fcInfo = !this.fcInfo}
                >
                  i
                </button>` : O}
        </h2>
        <div class="tabs" role="group" aria-label=${this.tr("plan.period")}>
          ${this.periods().map(([e, t]) => T`<button
                type="button"
                class=${this.shownPeriod() === e ? "on" : ""}
                aria-pressed=${this.shownPeriod() === e ? "true" : "false"}
                @click=${() => this.pick(e)}
              >
                ${this.tr(t)}
              </button>`)}
        </div>
      </div>
      ${this.fcInfo ? this.forecastInfo(e) : O}
      <div class="prices">
        ${this.shownPeriod() === "all" && H() ? T`${this.statCell(n, i, "plan.today")}
              ${!a && e.price_forecast?.mode === "use" ? this.thirdDayCell(1, "plan.tomorrow") : this.statCell(r, a, "plan.tomorrow", !0)}
              ${this.thirdDayCell()}` : T`<div class="cell now">
                  <span class="cap"
                    >${this.tr("plan.now", { time: c ? f(c.start, this.locale, this.timeZone) : "–" })}</span
                  >
                  <span class="value"
                    >${c?.buy == null ? "–" : s(c.buy, this.locale)}</span
                  >
                  <span class="sub">${this.tr("plan.per_kwh")}</span>
                </div>
                ${this.statCell(n, i, "plan.today")}
                ${!a && e.price_forecast?.mode === "use" ? this.thirdDayCell(1, "plan.tomorrow") : this.statCell(r, a, "plan.tomorrow", !0)}`}
      </div>
      ${this.notes(e, a)}${this.forecastNotes(e, t)}
      ${t.length ? this.chart(t) : T`<p class="empty">${this.tr("plan.no_quarters")}</p>`}
      ${this.legend(t)}
    </section>`;
	}
	renderEmbedded(e, t) {
		let n = z(e.quarters), r = n >= 0 ? e.quarters[n] : void 0, i = R(L(e.quarters, 0, this.timeZone)), a = R(L(e.quarters, 1, this.timeZone)), o = (e) => e ? `${s(e.min.buy, this.locale)} – ${s(e.max.buy, this.locale)}` : null, c = this.opts.title ?? this.tr("card.prices_short"), l = on(this.opts), u = this.opts.buttons ? T`<div
          class="cbuttons"
          role="group"
          aria-label=${this.tr("plan.period")}
        >
          ${this.periods().map(([e, t]) => T`<button
                type="button"
                class=${this.shownPeriod() === e ? "on" : ""}
                aria-pressed=${this.shownPeriod() === e ? "true" : "false"}
                @click=${() => this.pick(e)}
              >
                ${this.tr(t)}
              </button>`)}
        </div>` : O;
		return T`<section
      class="card embedded compact"
      aria-label=${c || this.tr("card.prices_short")}
    >
      <div class="chead">
        <div class="ctop">
          <span
            >${c ? T`<b class="ctitle">${c}</b>` : O}
            <span class="cmuted">${this.tr("card.now_short")}</span>
            <b class="cnow"
              >${r?.buy == null ? "–" : s(r.buy, this.locale)}</b
            ></span
          >
          ${u}
        </div>
        ${l.summary ? T`<span class="cmuted cranges"
                >${i ? T`${this.tr("card.today_short")} <b>${o(i)}</b>` : O}
                ${i ? " · " : ""}${this.tr("card.tomorrow_short")}
                <b>${o(a) ?? this.tr("card.tomorrow_at")}</b></span
              >` : O}
      </div>
      ${t.length ? this.chart(t) : T`<p class="empty">${this.tr("plan.no_quarters")}</p>`}
      ${l.legend ? this.legend(t) : O}
    </section>`;
	}
	spreadText(e) {
		let t = e.max.buy, n = St(e.avg, t);
		return n === null ? this.tr("plan.spread", { value: s(t - e.avg, this.locale) }) : this.tr("plan.spread", { value: `${n} %` });
	}
	spreadTitle(e) {
		let t = [
			this.tr("plan.spread2_how", {
				n: e.n,
				kwh: u(e.kwh, this.locale),
				high: s(e.high_avg, this.locale),
				low: s(e.low_avg, this.locale),
				diff: Nt(e.diff, this.locale)
			}),
			this.tr("plan.spread2_pays", { be: Nt(e.break_even, this.locale) }),
			this.tr(Pt(e) >= 0 ? "plan.spread2_gain" : "plan.spread2_loss", {
				eur: o(Math.abs(Pt(e)), this.locale),
				kwh: u(e.kwh, this.locale)
			}),
			this.tr("plan.spread2_later")
		];
		return e.market_pct != null && t.push(this.tr("plan.spread2_market", { pct: Math.round(e.market_pct) })), t.join("\n");
	}
	thirdDayCell(e = 2, t = "plan.day_after") {
		let n = L(this.allQuarters(), e, this.timeZone), r = R(n.map((e) => ({
			...e,
			indicative: !1
		})));
		if (!n.length || !r) return O;
		let i = this.view?.price_forecast?.source?.name ?? "";
		return T`<div class="cell third">
      <span class="cap"
        >${this.tr(t)} ·
        ${p(n[0].start, this.locale, this.timeZone)}</span
      >
      <span class="value"
        >${s(r.min.buy, this.locale)} –
        ${s(r.max.buy, this.locale)}</span
      >
      <span class="sub"
        >${this.tr("plan.stats", {
			avg: s(r.avg, this.locale),
			low: f(r.min.start, this.locale, this.timeZone),
			high: f(r.max.start, this.locale, this.timeZone)
		})}</span
      >
      <span class="sub">${this.tr("plan.day_after_source", { name: i })}</span>
    </div>`;
	}
	statCell(e, t, n, r = !1) {
		let i = e.length ? p(e[0].start, this.locale, this.timeZone) : "";
		if (!t) return T`<div class="cell">
        <span class="cap">${this.tr(n)} · ${i}</span>
        <span class="value small">${this.tr("plan.unknown")}</span>
        <span class="sub">${r ? this.tr("plan.expected_at") : ""}</span>
      </div>`;
		let a = r && this.view?.tomorrow_known_at ? ` · ${this.tr("plan.known_at", { time: f(this.view.tomorrow_known_at, this.locale, this.timeZone) })}` : "";
		return T`<div class="cell">
      <span class="cap">${this.tr(n)} · ${i}</span>
      ${(() => {
			let e = this.view?.spread?.[r ? "tomorrow" : "today"] ?? null, n = T`${s(t.min.buy, this.locale)} –
        ${s(t.max.buy, this.locale)}`;
			return e ? T`<span class="value">${n}</span>
            <span
              class="spread2 ${e.pays ? "pays" : ""}"
              title=${this.spreadTitle(e)}
              >${this.tr("plan.spread2", { diff: Nt(e.diff, this.locale) })}<span
                class="th"
              >
                ·
                ${this.tr("plan.spread2_from", { be: Nt(e.break_even, this.locale) })}</span
              ></span
            >` : T`<span class="value"
          >${n}<span class="spread" title=${this.tr("plan.spread_title")}
            >${this.spreadText(t)}</span
          ></span
        >`;
		})()}
      <span class="sub"
        >${this.tr("plan.stats", {
			avg: s(t.avg, this.locale),
			low: f(t.min.start, this.locale, this.timeZone),
			high: f(t.max.start, this.locale, this.timeZone)
		})}${a}</span
      >
      ${this.sunLine(e, r)}
    </div>`;
	}
	sunLine(e, t) {
		let n = At(e);
		return n ? T`<span class="sub sun"
      ><span class="dot"></span>${this.tr(t ? "plan.sun_day" : "plan.sun_today", { kwh: u(n.total, this.locale) })}${!t && n.rest > .05 && n.rest < n.total - .05 ? ` · ${this.tr("plan.sun_rest", { kwh: u(n.rest, this.locale) })}` : ""}</span
    >` : O;
	}
	notes(e, t) {
		let n = [];
		this.missingMarkup !== null && n.push(T`<p class="note warn">
          ${this.tr("plan.markup_missing", { supplier: this.missingMarkup })}
          <button
            type="button"
            class="link"
            @click=${() => this.dispatchEvent(new CustomEvent("zephyr-open-settings", {
			detail: "tariffs",
			bubbles: !0,
			composed: !0
		}))}
          >
            ${this.tr("plan.markup_missing_link")}
          </button>
        </p>`);
		let r = jt(e, Date.now(), this.timeZone);
		r && e.force_charge && n.push(T`<p
          class="note forced"
          title=${this.tr("plan.force_since", { time: f(e.force_charge, this.locale, this.timeZone) })}
        >
          ${this.tr(`plan.${r.key}`, { time: f(r.at ?? e.force_charge, this.locale, this.timeZone) })}
          <button
            type="button"
            class="link"
            @click=${() => this.dispatchEvent(new CustomEvent("zephyr-force-charge", {
			detail: !1,
			bubbles: !0,
			composed: !0
		}))}
          >
            ${this.tr("plan.force_stop")}
          </button>
        </p>`), e.state === "no_prices" && n.push(T`<p class="note warn">${this.tr("plan.no_prices")}</p>`), e.state === "price_reserve" && n.push(T`<p class="note">${this.tr("plan.reserve")}</p>`);
		let i = this.allQuarters().find((e) => e.forecast_only), a = !!e.estimate_day && Mt(e.estimate_day.from, Date.now(), this.timeZone) >= 2, s = !!i && !a && this.shownPeriod() === "all" && !t && this.period !== "today";
		s ? n.push(T`<p class="note">
          ${this.tr("plan.forecast_both", {
			date: p(i.start, this.locale, this.timeZone),
			name: e.price_forecast?.source?.name ?? "jeroen.nl"
		})}
        </p>`) : i && !a && this.shownPeriod() === "all" && n.push(T`<p class="note">
          ${this.tr("plan.forecast_only", {
			date: p(i.start, this.locale, this.timeZone),
			name: e.price_forecast?.source?.name ?? ""
		})}
        </p>`);
		let c = e.estimate_day;
		if (c && this.shownPeriod() === "all" && Mt(c.from, Date.now(), this.timeZone) >= 2) {
			let t = p(c.from, this.locale, this.timeZone);
			n.push(T`<p class="note">
          ${this.tr(c.source === "forecast" ? "plan.estimate_forecast" : "plan.estimate_pattern", {
				date: t,
				name: e.price_forecast?.source?.name ?? c.forecast_source ?? ""
			})}
        </p>`);
		}
		if (!t && this.period !== "today" && !s) {
			let t = e.price_forecast, r = t?.mode === "use" && t.slots.length ? "plan.indicative_forecast" : "plan.indicative";
			n.push(T`<p class="note">
          ${this.tr(r, { name: t?.source?.name ?? "jeroen.nl" })}
        </p>`);
		}
		let l = e.curtail_mode === "curtail_off" ? wt(e.quarters, this.timeZone) : null;
		return l && l.cost >= .01 && n.push(T`<p class="note warn negnote">
          ${this.tr(`plan.neg_${l.when}`, {
			hours: tn(l.hours, this.locale),
			euro: o(l.cost, this.locale)
		})}
          <button
            type="button"
            class="link"
            @click=${() => this.dispatchEvent(new CustomEvent("zephyr-open-settings", {
			detail: "planner:curtail",
			bubbles: !0,
			composed: !0
		}))}
          >
            ${this.tr("plan.neg_link")}
          </button>
        </p>`), n.length ? T`${n}` : O;
	}
	forecastInfo(e) {
		let t = e.price_forecast?.value !== "mid";
		return T`<div class="fcinfo" role="note">
      <p>
        <span class="fsw fbar"></span
        >${this.tr(t ? "plan.fc_info_bar_low" : "plan.fc_info_bar_mid")}
      </p>
      <p><span class="fsw fdash"></span>${this.tr("plan.fc_info_line")}</p>
      <p><span class="fsw fband2"></span>${this.tr("plan.fc_info_band")}</p>
      ${t ? T`<p class="muted">${this.tr("plan.fc_info_careful")}</p>` : O}
    </div>`;
	}
	forecastNotes(e, t) {
		let n = e.price_forecast;
		if (!n || !n.slots.length) return O;
		let r = dt(n), i = T` · ${this.tr(`plan.${r}`, { action: this.tr(`plan.fc_action_${n.compare?.action_with ?? "H"}`) })} ·
      <span class="src"
        >${this.tr("plan.fc_source", { name: n.source.name })}</span
      >`, a = ft(n.slots, t, this.timeZone), o = this.bandLine(n);
		return a.length ? T`${a.map((e, t) => T`<p class="fcline">
          <b
            >${this.tr("plan.fc_label")}
            ${p(e.max.start, this.locale, this.timeZone)}</b
          >
          · ${s(e.min.buy, this.locale)} –
          ${s(e.max.buy, this.locale)} ·
          ${this.tr("plan.fc_stats", {
			avg: s(e.avg, this.locale),
			lowat: f(e.min.start, this.locale, this.timeZone),
			at: f(e.max.start, this.locale, this.timeZone)
		})}${t === a.length - 1 ? i : O}
        </p>`)}${o}` : T`<p class="fcline">
          <b>${this.tr("plan.fc_label")}</b>${i}
        </p>
        ${o}`;
	}
	bandLine(e) {
		if (e.value === "mid") return O;
		let t = Object.values(e.band_scales ?? {});
		if (!t.length) return O;
		let n = Math.max(...t);
		return T`<p class="fcline muted">
      ${this.tr("plan.fc_band_low", { x: i(this.locale, { maximumFractionDigits: 1 }).format(n) })}
      <button
        type="button"
        class="link"
        @click=${() => this.dispatchEvent(new CustomEvent("zephyr-open-settings", {
			detail: "sources",
			bubbles: !0,
			composed: !0
		}))}
      >
        ${this.tr("plan.fc_band_link")}
      </button>
    </p>`;
	}
	chart(e) {
		let t = e.length, n = Et(H() ? this.allQuarters() : this.view?.quarters ?? e, this.timeZone), r = gt(e), i = e.length ? new Date(e[0].start).getTime() : 0, a = e.length ? new Date(e[t - 1].start).getTime() : 0;
		for (let e of this.forecastSlots()) {
			let t = new Date(e.start).getTime();
			t >= i && t <= a && (r.hi = Math.max(r.hi, Math.ceil(e.buy_high * 20) / 20));
		}
		let c = z(e), l = (e) => `${(e / t * 100).toFixed(3)}%`, u = I(e, this.timeZone), d = u.length > 1 ? new Date(L(e, 1, this.timeZone)[0].start).getTime() : null, m = (d === null ? -1 : e.findIndex((e) => new Date(e.start).getTime() >= d)) > 0 ? u.slice(1).map((t, n) => {
			let r = L(e, n + 1, this.timeZone)[0];
			return r ? e.indexOf(r) : -1;
		}).filter((e) => e > 0) : [], h = [];
		for (let t = 0; t < u.length; t++) {
			let n = R(L(e, t, this.timeZone));
			n && (h.push({
				q: n.min,
				i: e.indexOf(n.min),
				kind: "plan.lowest"
			}), h.push({
				q: n.max,
				i: e.indexOf(n.max),
				kind: "plan.highest"
			}));
		}
		let g = this.embedded, _ = this.sellMode(), v = g ? on(this.opts) : {
			labels: !0,
			now: !0,
			axis: !0,
			soc: !0,
			summary: !0,
			legend: !0,
			lane: !0
		}, ee = g ? this.opts.colors ?? "price" : "price", te = vt(e, g ? this.period === "both" || this.period === "all" ? 12 : 6 : this.period === "both" ? 6 : this.period === "all" ? 9 : 3, this.timeZone), y = this.sel !== null && this.sel < t ? this.sel : null, b = yt(e, this.view?.soc_now ?? null), ne = bt(e, this.view?.soc_now ?? null), re = r.lo < 0 ? (0 - r.lo) / (r.hi - r.lo) * 100 : null;
		return T`<div class="scroll">
      <div
        class="chart ${t > 100 ? "wide" : ""} ${g ? "compact" : ""} ${g && v.axis ? "withaxis" : ""}"
      >
        <div class="axis left" aria-hidden="true">
          <span>${o(r.hi, this.locale)}</span
          ><span>${o((r.hi + r.lo) / 2, this.locale)}</span
          ><span>${o(r.lo, this.locale)}</span>
        </div>
        <div class="axis right" aria-hidden="true">
          <span>100 %</span><span>50 %</span><span>0 %</span>
        </div>
        <div
          class="plot"
          tabindex="0"
          role="img"
          aria-label=${this.summary(e)}
          @pointermove=${(e) => this.hover(e, t)}
          @pointerleave=${() => this.sel = null}
          @keydown=${(e) => this.key(e, t, c)}
          @blur=${() => this.sel = null}
        >
          <div class="grid" style="top:0"></div>
          <div class="grid" style="top:50%"></div>
          ${re === null ? O : T`<div class="zero" style="bottom:${re}%"></div>`}
          ${e.map((e, t) => {
			if (e.buy === null) return O;
			let i = _t(e.buy, r), a = _ === "split" ? en(e.buy, e.sell) : null, o = `bar${e.past ? " past" : ""}${e.indicative ? " ind" : ""}${t === c ? " cur" : ""}${t === y ? " focus" : ""}`, s = t === c || t === y ? null : ee === "action" ? e.action ? B(e.action) : null : ee === "mono" ? null : kt(n.get(e.start)), u = e.sell !== null && e.sell < 0 ? _t(e.sell, r) : null, d = a ? _t(a.value, r) : null;
			return T`<div
                class=${o}
                style="left:${l(t)};width:${l(1)};bottom:${i.bottom}%;height:${i.height}%${s ? `;--bar:${s}` : ""}"
              ></div>
              ${d ? T`<div class=${`sbar${e.past ? " past" : ""}${a?.over ? " over" : ""}`} style="left:${l(t)};width:${l(1)};bottom:${d.bottom}%;height:${d.height}%${s ? `;--bar:${s}` : ""}"></div>` : O}
              ${u ? T`<div class=${`neg${e.past ? " past" : ""}`} style="left:${l(t)};width:${l(1)};bottom:${u.bottom}%;height:${u.height}%"></div>` : O}
              ${e.bonus_pct ? T`<span class=${`bonus${e.past ? " past" : ""}`} style="left:${l(t)};width:${l(1)}"></span>` : O}
              ${(e.curtail_kwh ?? 0) > 0 ? T`<span class="cut" style="left:${l(t + .5)}" title=${this.tr("plan.curtail_mark")}></span>` : O}`;
		})}
          <svg
            viewBox="0 0 ${t} 100"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            ${ut(e, this.forecastSlots(), r).map((e) => E`<polygon class="fband" points=${e.band}></polygon><polyline class="fline" points=${e.line}></polyline>`)}
            ${_ === "line" ? Jt(e, r).map((e) => E`<polyline class="sline" points=${e}></polyline>`) : O}
            ${v.soc ? ne.map((e) => E`<polyline class="halo" points=${e}></polyline><polyline class="soc measured" points=${e}></polyline>`) : O}
            ${v.soc && b ? E`<polyline class="halo" points=${b}></polyline><polyline class="soc" points=${b}></polyline>` : O}
          </svg>
          ${m.map((t) => T`<div class="split" style="left:${l(t)}"></div>
                ${v.labels ? T`<span
                        class="dayname"
                        style="left:calc(${l(t)} + 6px)"
                        >${p(e[t].start, this.locale, this.timeZone)}</span
                      >` : O}`)}
          ${(v.labels ? g ? sn(h, t, c) : h : []).map(({ q: e, i: n }) => {
			let i = Math.min(94, Math.max(6, (n + .5) / t * 100)), a = _t(e.buy, r);
			return T`<span
              class="mark"
              style="left:${i}%;bottom:calc(${a.bottom + a.height}% + 6px)"
              >${s(e.buy, this.locale)} ·
              ${f(e.start, this.locale, this.timeZone)}</span
            >`;
		})}
          ${c >= 0 && v.now ? T`<div class="nowline" style="left:${l(c)}"></div>
                  <span class="nowpill" style="left:${l(c)}"
                    >${this.tr("plan.now_short")}</span
                  >` : O}
          ${y === null ? O : this.tooltip(e[y], y, t)}
        </div>
        <div
          class="band"
          aria-hidden="true"
          ?hidden=${this.embedded && this.opts.lane === !1}
        >
          ${ht(e).map((e) => T`<div
                class=${e.past ? "seg past" : "seg"}
                style="flex:${e.count} 1 0;background:${e.action ? B(e.action) : "transparent"}"
              ></div>`)}
        </div>
        ${this.embedded ? O : T`${this.sun(e)} ${this.runLane(e)} ${this.flexLane(e)}`}
        <div class="ticks" aria-hidden="true">
          ${te.map((t) => T`<span style="left:${l(t)}">${f(e[t].start, this.locale, this.timeZone)}</span>`)}
        </div>
      </div>
    </div>`;
	}
	runLane(e) {
		let t = Ct(e, this.runs);
		if (!t.length) return O;
		let n = e.length;
		return T`<div
      class="runlane"
      style="height:${(Math.max(...t.map((e) => e.row)) + 1) * 20}px"
      aria-label=${this.tr("plan.runs_label")}
    >
      ${t.map((e) => T`<div
            class="run"
            style="left:${(e.left / n * 100).toFixed(3)}%;width:${(e.width / n * 100).toFixed(3)}%;top:${e.row * 20}px"
            title=${e.name}
          >
            ${e.fixed ? "🔒 " : ""}${e.name}
          </div>`)}
    </div>`;
	}
	flexLane(e) {
		let t = at(e, this.view?.flex ?? [], this.view?.planned_loads ?? []);
		if (!t.length) return O;
		let n = e.length;
		return T`<div
      class="runlane"
      style="height:${(Math.max(...t.map((e) => e.row)) + 1) * 20}px"
      aria-label=${this.tr("plan.flex_label")}
    >
      ${t.map((e) => T`<div
            class="run flex${e.own ? " own" : e.block.battery === "free" ? "" : " hold"}"
            style="left:${(e.left / n * 100).toFixed(3)}%;width:${(e.width / n * 100).toFixed(3)}%;top:${e.row * 20}px"
            title=${e.own ? this.ownTitle(e.block) : this.flexTitle(e.block)}
          >
            ${e.label ? T`${e.block.name} ·
                  ${i(this.locale, { maximumFractionDigits: 1 }).format(e.block.kw)}
                  kW` : O}
          </div>`)}
    </div>`;
	}
	ownTitle(e) {
		return this.tr("plan.tip_own", {
			name: e.name,
			kw: i(this.locale, { maximumFractionDigits: 1 }).format(e.kw)
		});
	}
	flexTip(e) {
		let t = It(e), n = {
			name: e.name,
			kw: i(this.locale, { maximumFractionDigits: 1 }).format(e.kw),
			via: Ft(e) ?? "ZEPHYR",
			w: t ? `${i(this.locale).format(Math.round(t.w))} W` : ""
		};
		if (!t) return this.tr("plan.tip_flex", n);
		let r = t.key === "waits" ? "plan.tip_flex_hold" : t.key === "limit_per_set" ? "plan.tip_flex_limit_per_set" : "plan.tip_flex_limit";
		return this.tr(r, n);
	}
	flexTitle(e) {
		return this.tr(Ft(e) ? "plan.flex_line_via" : "plan.flex_line", {
			name: e.name,
			from: f(e.start, this.locale, this.timeZone),
			to: f(e.end, this.locale, this.timeZone),
			kw: i(this.locale, { maximumFractionDigits: 1 }).format(e.kw),
			kwh: u(e.kwh, this.locale, 1),
			cost: e.cost == null ? "–" : o(e.cost, this.locale),
			via: Ft(e) ?? ""
		});
	}
	sun(e) {
		let t = xt(e);
		return t ? T`<div class="sunlane" aria-hidden="true">
      ${t.map((e) => T`<div class="sq">
            ${e.height > 0 ? T`<i class=${`${e.past ? "" : "fut"}${e.over ? " over" : ""}`} style="height:${e.height}%"></i>` : O}
          </div>`)}
    </div>` : O;
	}
	hover(e, t) {
		let n = e.currentTarget.getBoundingClientRect(), r = Math.floor((e.clientX - n.left) / n.width * t);
		this.sel = Math.max(0, Math.min(t - 1, r));
	}
	key(e, t, n) {
		let r = e.shiftKey ? 4 : 1;
		if (e.key === "ArrowRight") this.sel = Math.min(t - 1, (this.sel ?? Math.max(n, 0)) + r);
		else if (e.key === "ArrowLeft") this.sel = Math.max(0, (this.sel ?? Math.max(n, 0)) - r);
		else if (e.key === "Escape") this.sel = null;
		else return;
		e.preventDefault();
	}
	skippedForStart(e) {
		if (e.past) return !1;
		let t = new Date(e.start).getTime();
		return (this.view?.why_notes ?? []).some((e) => e.code === "skip_start_cost" && t >= new Date(e.from).getTime() && t < new Date(e.to).getTime());
	}
	tooltip(e, t, n) {
		let r = (t + .5) / n * 100, a = (r > 60 ? "right" : "left") == "left" ? `left:calc(${r}% + 10px)` : `right:calc(${100 - r}% + 10px)`, l = e.action ? (e.empty && !e.past ? this.tr("plan.tip_empty") : this.tr(`action.${e.action}`)) + (e.past ? ` (${this.tr("plan.actual")})` : e.indicative ? ` (${this.tr("plan.indicative_short")})` : "") : e.past ? this.tr("plan.no_record") : null;
		return T`<div class="tip" role="status" style=${a}>
      <strong
        >${p(e.start, this.locale, this.timeZone)}
        ${f(e.start, this.locale, this.timeZone)}</strong
      >
      ${e.buy === null ? T`<span>${this.tr("plan.unknown")}</span>` : T`<span
                >${this.tr("plan.tip_buy", { price: s(e.buy, this.locale) })}</span
              >
              <span class=${e.sell !== null && e.sell < 0 ? "negtext" : ""}
                >${this.tr(e.bonus_pct ? "plan.tip_sell_bonus" : "plan.tip_sell", {
			price: s(e.sell, this.locale),
			pct: e.bonus_pct ?? 0
		})}</span
              >
              ${e.sell === null ? O : T`<span class="muted"
                      >${this.tr("plan.tip_spread", { price: s(e.buy - e.sell, this.locale) })}</span
                    >`}
              ${(e.curtail_kwh ?? 0) > 0 ? T`<span
                      >${this.tr("plan.tip_curtail", {
			price: s(e.sell, this.locale),
			kwh: u(e.curtail_kwh ?? 0, this.locale, 1)
		})}</span
                    >` : (e.export_cost ?? 0) > 0 ? T`<span
                        >${this.tr("plan.tip_export_cost", { euro: o(e.export_cost ?? 0, this.locale) })}</span
                      >` : O}`}
      ${l ? T`<span>${l}</span>` : O}
      ${e.soc === null ? O : T`<span>${this.tr(e.past ? "plan.tip_soc_past" : "plan.tip_soc", { soc: d(e.soc, this.locale) })}</span>`}
      ${e.solar !== null && e.load !== null ? T`<span
              >${this.tr(e.past ? "plan.tip_energy_past" : "plan.tip_energy", {
			solar: u(e.solar, this.locale, 2),
			load: u(e.load, this.locale, 2)
		})}</span
            >` : O}
      ${this.skippedForStart(e) ? T`<span>${this.tr("plan.tip_skip_start_cost")}</span>` : O}
      ${e.excluded ? T`<span>${this.tr("plan.tip_airco", { kwh: u(e.excluded, this.locale, 2) })}</span>` : O}
      ${e.appliances ? T`<span>${this.tr("plan.tip_appliances", { kwh: u(e.appliances, this.locale, 2) })}</span>` : O}
      ${st(e, this.view?.flex ?? []).map((e) => T`<span>${this.flexTip(e)}</span>`)}
      ${(e.planned_loads ?? []).map((e) => {
			let t = (this.view?.planned_loads ?? []).find((t) => t.key === e.key);
			return T`<span
          >${this.tr("plan.tip_own", {
				name: t?.name ?? e.key,
				kw: i(this.locale, { maximumFractionDigits: 1 }).format(e.kw)
			})}</span
        >`;
		})}
      ${e.breaker_charge_cap_w != null && !e.past ? T`<span
              >${this.tr(this.breakerNames ? "plan.tip_breaker" : "plan.tip_breaker_plain", {
			kw: c(e.breaker_charge_cap_w, this.locale),
			names: this.breakerNames
		})}</span
            >` : O}
    </div>`;
	}
	summary(e) {
		let t = R(e);
		return t ? this.tr("plan.aria", {
			low: s(t.min.buy, this.locale),
			low_time: f(t.min.start, this.locale, this.timeZone),
			high: s(t.max.buy, this.locale),
			high_time: f(t.max.start, this.locale, this.timeZone)
		}) : this.tr("plan.title");
	}
	legend(e = []) {
		let t = e.some((e) => e.sell !== null && e.sell < 0), n = (e, t, n = "sw") => T`<span class="li"
        ><span class=${n} style="background:${e}"></span
        >${this.tr(t)}</span
      >`;
		return T`<div class="legend">
      <span class="li"
        ><span
          class="sw"
          style="background:${kt({
			band: "cheap",
			k: .6
		})}"
        ></span
        ><span class="sw" style="background:var(--z-bar)"></span
        ><span
          class="sw"
          style="background:${kt({
			band: "dear",
			k: .6
		})}"
        ></span
        >${this.tr("plan.legend_price_bands")}</span
      >
      ${n(B("charge"), "action.charge")}
      ${n(B("deliver"), "action.deliver")}
      ${n(B("hold"), "action.hold")}
      ${n(B("export"), "action.export")}
      ${e.some((e) => e.action === "hold_export") ? n(B("hold_export"), "action.hold_export") : O}
      ${e.some((e) => e.empty && !e.past) ? n(B("empty"), "plan.legend_empty") : O}
      ${this.embedded ? O : n("var(--z-solar)", "plan.legend_solar")}
      ${this.embedded ? O : n("var(--z-solar-over)", "plan.legend_solar_over")}
      ${this.sellMode() === "split" ? n("color-mix(in srgb, var(--z-bar) 45%, var(--z-card))", "plan.legend_sell_part") : O}
      ${this.sellMode() === "line" ? n("color-mix(in srgb, var(--z-text) 60%, var(--z-card))", "plan.legend_sell", "sw thin") : O}
      ${t ? n("var(--z-red, #d64545)", "plan.legend_negative") : O}
      ${e.some((e) => e.bonus_pct) ? n("var(--z-bonus)", "plan.legend_bonus", "sw thin") : O}
      ${(this.view?.flex ?? []).length ? n("var(--z-flex)", "plan.legend_flex") : O}
      ${(this.view?.planned_loads ?? []).length ? n("var(--z-own)", "plan.legend_own") : O}
      ${this.embedded && !on(this.opts).soc ? O : T`<span class="li"
                ><span class="line solid"></span
                >${this.tr("plan.legend_soc_past")}</span
              >
              <span class="li"
                ><span class="line"></span>${this.tr("plan.legend_soc")}</span
              >`}
    </div>`;
	}
	static {
		this.styles = [b`
      :host {
        display: block;
      }
      h2 .info {
        margin-left: 6px;
        width: 20px;
        height: 20px;
        border-radius: 50%;
        border: 1px solid var(--z-accent, #7fa7dc);
        background: transparent;
        color: var(--z-accent, #7fa7dc);
        font: italic 600 12px/1 serif;
        cursor: pointer;
        vertical-align: 2px;
      }
      h2 .info.on {
        background: var(--z-accent-soft, rgba(127, 167, 220, 0.2));
      }
      .fcinfo {
        background: var(--z-accent-soft, rgba(127, 167, 220, 0.12));
        border-radius: 8px;
        padding: 8px 12px;
        margin: 0 0 10px;
        font-size: 12.5px;
      }
      .fcinfo p {
        margin: 3px 0;
        display: flex;
        align-items: center;
        gap: 8px;
      }
      .fcinfo .muted {
        color: var(--z-muted);
      }
      .fcinfo .fsw {
        flex: none;
        width: 18px;
        height: 10px;
        border-radius: 2px;
      }
      .fcinfo .fsw.fbar {
        background: var(--z-bar);
        opacity: 0.55;
      }
      .fcinfo .fsw.fdash {
        height: 0;
        border-top: 2px dashed var(--z-text);
        border-radius: 0;
      }
      .fcinfo .fsw.fband2 {
        background: var(--z-accent, #7fa7dc);
        opacity: 0.3;
      }
      .card {
        background: var(--z-card);
        border: 1px solid var(--z-border);
        border-radius: 16px;
        padding: 20px 24px 18px;
        display: flex;
        flex-direction: column;
        gap: 16px;
        color: var(--z-text);
        font-family: var(--z-font);
      }
      .sun .dot {
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 2px;
        background: var(--z-sun, #f2c94c);
        margin-right: 6px;
        vertical-align: 0;
      }
      .spread2 {
        display: inline-block;
        margin: 4px 0 2px;
        padding: 2px 10px;
        border-radius: 999px;
        background: var(--z-chip-bg, rgba(127, 127, 127, 0.14));
        font-size: 12px;
        font-weight: 600;
        white-space: nowrap;
        align-self: flex-start;
      }
      .spread2.pays {
        background: rgba(95, 192, 139, 0.16);
        color: #5fc08b;
      }
      .spread2 .th {
        font-weight: 400;
        opacity: 0.8;
      }
      .spread {
        margin-left: 10px;
        padding: 2px 8px;
        border-radius: 999px;
        background: var(--z-info-bg);
        font-family: var(--z-font);
        font-size: 12px;
        font-weight: 600;
        vertical-align: middle;
        white-space: nowrap;
      }
      .chart.compact {
        padding: 20px 0 0 0;
      }
      .chart.compact .axis,
      .chart.compact .nowpill {
        display: none;
      }
      /* OPDRACHT-ui-prijskaart-opties: the prices on the left, on request. */
      .chart.compact.withaxis {
        padding-left: 44px;
      }
      .chart.compact.withaxis .axis.left {
        display: flex;
        top: 20px;
        width: 38px;
        font-size: 10px;
      }
      .chart.compact .band {
        height: 5px;
        margin-top: 4px;
      }
      .chart.compact .ticks span {
        font-size: 10px;
      }
      /* Period buttons in the header, right of the price now (mock A, 04-12). */
      .ctop {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 6px 8px;
        flex-wrap: wrap;
      }
      .cbuttons {
        display: inline-flex;
        padding: 2px;
        border-radius: 999px;
        background: var(--z-track);
      }
      .cbuttons button {
        min-height: 26px;
        padding: 0 10px;
        border: 0;
        border-radius: 999px;
        background: none;
        color: var(--z-muted);
        font: inherit;
        font-size: 12px;
        cursor: pointer;
      }
      .cbuttons button.on {
        background: var(--z-text);
        color: var(--z-on-text, #111);
        font-weight: 600;
      }
      .chead {
        display: flex;
        flex-direction: column;
        gap: 2px;
      }
      .ctitle {
        font-size: 14px;
        margin-right: 6px;
      }
      .cmuted {
        color: var(--z-muted);
        font-size: 12px;
      }
      .cmuted b {
        color: var(--z-text);
      }
      .cnow {
        font-family: var(--z-font-head);
        font-size: 20px;
        font-variant-numeric: tabular-nums;
      }
      .card.embedded {
        background: none;
        border: 0;
        border-radius: 0;
        padding: 0;
        gap: 10px;
      }
      .band[hidden] {
        display: none;
      }
      .skeleton {
        height: 320px;
        border-radius: 12px;
        background: var(--z-track);
      }
      .head {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
      }
      h2 {
        margin: 0;
        font-family: var(--z-font-head);
        font-size: 20px;
      }
      .tabs {
        display: flex;
        gap: 4px;
        padding: 4px;
        border-radius: 999px;
        background: var(--z-bg);
        border: 1px solid var(--z-border);
      }
      .tabs button {
        min-height: 36px;
        padding: 0 16px;
        border: 0;
        border-radius: 999px;
        background: transparent;
        color: var(--z-text);
        font: inherit;
        font-size: 14px;
        cursor: pointer;
      }
      .tabs button.on {
        background: var(--z-text);
        color: var(--z-on-text);
        font-weight: 600;
      }
      .tabs button:focus-visible,
      .plot:focus-visible {
        outline: 2px solid var(--z-charge);
        outline-offset: 2px;
      }
      .prices {
        display: flex;
        flex-wrap: wrap;
        border: 1px solid var(--z-border);
        border-radius: 12px;
        overflow: hidden;
      }
      .cell {
        flex: 1 1 220px;
        padding: 12px 16px;
        display: flex;
        flex-direction: column;
        gap: 2px;
        border-left: 1px solid var(--z-border);
        margin-left: -1px;
      }
      .cell.now {
        flex: 1 1 150px;
        background: var(--z-bg);
      }
      .cap {
        font-size: 12px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: var(--z-muted);
      }
      .value {
        font-family: var(--z-font-head);
        font-size: 22px;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
      }
      .value.small {
        font-size: 18px;
      }
      .sub {
        font-size: 13px;
        color: var(--z-muted);
        font-variant-numeric: tabular-nums;
      }
      .note {
        margin: 0;
        padding: 10px 14px;
        border-radius: 10px;
        background: var(--z-info-bg);
        font-size: 14px;
        line-height: 1.5;
      }
      .note.forced {
        border-color: color-mix(in srgb, var(--z-charge) 50%, transparent);
      }
      .note.warn {
        background: var(--z-warn-bg);
        color: var(--z-warn-text);
      }
      .empty {
        margin: 0;
        color: var(--z-muted);
      }
      .scroll {
        overflow-x: auto;
        overflow-y: visible;
      }
      .chart {
        position: relative;
        padding: 26px 44px 0 52px;
      }
      .axis {
        position: absolute;
        top: 26px;
        height: var(--z-plot-h, 220px);
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        font-size: 12px;
        color: var(--z-muted);
        font-variant-numeric: tabular-nums;
      }
      .axis.left {
        left: 0;
        width: 46px;
        text-align: right;
      }
      .axis.right {
        right: 0;
        width: 40px;
        white-space: nowrap;
      }
      .plot {
        position: relative;
        height: var(--z-plot-h, 220px);
        border-bottom: 1px solid var(--z-border);
        touch-action: pan-x;
      }
      .grid {
        position: absolute;
        left: 0;
        right: 0;
        border-top: 1px dashed var(--z-border);
      }
      .zero {
        position: absolute;
        left: 0;
        right: 0;
        border-top: 1px solid var(--z-muted);
      }
      .bar {
        position: absolute;
        box-sizing: border-box;
        /* A see-through gap, not one in --z-card: on a dashboard the card's own background differs
           and the gaps showed as black lines (31-12). */
        border-left: 0.5px solid transparent;
        background: var(--bar, var(--z-bar));
        background-clip: padding-box;
      }
      .bar.past {
        opacity: 0.4;
      }
      .sbar {
        position: absolute;
        box-sizing: border-box;
        border-left: 0.5px solid transparent;
        /* The export part lighter, towards the background; the part above it (the difference to the
           import price) keeps the bar's full colour. Not the export action colour, which the
           legend already uses for *Terugleveren*. */
        background: color-mix(
          in srgb,
          var(--bar, var(--z-bar)) 45%,
          var(--z-card)
        );
        background-clip: padding-box;
        pointer-events: none;
      }
      .sline {
        fill: none;
        stroke: color-mix(in srgb, var(--z-text) 60%, var(--z-card));
        stroke-width: 1.5px;
        vector-effect: non-scaling-stroke;
      }
      .fline {
        fill: none;
        stroke: var(--z-text);
        stroke-width: 1.5px;
        stroke-dasharray: 4 3;
        vector-effect: non-scaling-stroke;
      }
      .fband {
        fill: var(--z-text);
        opacity: 0.08;
        stroke: none;
      }
      .fcline {
        margin: -4px 2px 0;
        font-size: 12px;
        line-height: 1.5;
        color: var(--z-muted);
        font-variant-numeric: tabular-nums;
      }
      .fcline b {
        color: var(--z-text);
        font-weight: 600;
      }
      .fcline .src {
        font-size: 9px;
        opacity: 0.8;
      }
      .bar.ind {
        /* Forecast quarters: the same colour, fainter (no stripes; the dashed line shows the forecast). */
        opacity: 0.45;
      }
      .bar.cur {
        background: var(--z-text);
        opacity: 1;
      }
      .bar.focus {
        background: var(--z-charge);
        opacity: 1;
      }
      svg {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
        overflow: visible;
        pointer-events: none;
      }
      .halo,
      .soc {
        fill: none;
        stroke-linejoin: round;
        vector-effect: non-scaling-stroke;
      }
      .halo {
        stroke: var(--z-card);
        stroke-width: 7;
      }
      .soc {
        stroke: var(--z-text);
        stroke-width: 3;
        stroke-dasharray: 6 5;
      }
      .soc.measured {
        stroke-dasharray: none;
        opacity: 0.7;
      }
      .split {
        position: absolute;
        top: -20px;
        bottom: 0;
        border-left: 1px solid var(--z-border);
      }
      .dayname {
        position: absolute;
        top: -22px;
        font-size: 12px;
        font-weight: 600;
        color: var(--z-muted);
        white-space: nowrap;
      }
      .mark {
        position: absolute;
        transform: translateX(-50%);
        padding: 2px 8px;
        border-radius: 999px;
        background: var(--z-card);
        border: 1px solid var(--z-border);
        font-size: 11px;
        font-weight: 600;
        white-space: nowrap;
        font-variant-numeric: tabular-nums;
        pointer-events: none;
      }
      .nowline {
        position: absolute;
        top: -8px;
        bottom: 0;
        border-left: 2px solid var(--z-text);
        pointer-events: none;
      }
      .nowpill {
        position: absolute;
        top: -26px;
        transform: translateX(-50%);
        padding: 2px 8px;
        border-radius: 999px;
        background: var(--z-text);
        color: var(--z-on-text);
        font-size: 11px;
        font-weight: 600;
        pointer-events: none;
      }
      .tip {
        position: absolute;
        top: 8px;
        z-index: 2;
        min-width: 170px;
        padding: 10px 12px;
        border-radius: 10px;
        background: var(--z-card);
        border: 1px solid var(--z-border);
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
        display: flex;
        flex-direction: column;
        gap: 2px;
        font-size: 13px;
        font-variant-numeric: tabular-nums;
        pointer-events: none;
      }
      .band {
        display: flex;
        height: 14px;
        margin-top: 6px;
        border-radius: 4px;
        overflow: hidden;
        background: var(--z-track);
      }
      .seg + .seg {
        /* A subtle edge between the blocks instead of patterns. */
        box-shadow: inset 1px 0 0 var(--z-card);
      }
      .seg.past {
        opacity: 0.4;
      }
      .neg {
        position: absolute;
        background: var(--z-red, #d64545);
        opacity: 0.8;
        border-radius: 0 0 2px 2px;
      }
      .neg.past {
        opacity: 0.35;
      }
      /* OPDRACHT-horizon-overmorgen §2: a thin yellow stripe under each quarter with a solar bonus on export. */
      .bonus {
        position: absolute;
        bottom: 0;
        height: 3px;
        background: var(--z-bonus);
        pointer-events: none;
      }
      .bonus.past {
        opacity: 0.45;
      }
      .legend .sw.thin {
        height: 3px;
        align-self: center;
      }
      .cut {
        position: absolute;
        bottom: 2px;
        width: 10px;
        height: 10px;
        margin-left: -5px;
        border-radius: 2px;
        background:
          linear-gradient(
            135deg,
            transparent 42%,
            var(--z-red, #d64545) 42% 58%,
            transparent 58%
          ),
          var(--z-solar);
        opacity: 0.9;
      }
      .negtext {
        color: var(--z-red, #d64545);
        font-weight: 600;
      }
      .negnote {
        display: flex;
        flex-wrap: wrap;
        gap: 6px 12px;
        align-items: center;
      }
      button.link {
        border: 0;
        background: none;
        padding: 0;
        font: inherit;
        font-weight: 700;
        color: inherit;
        text-decoration: underline;
        cursor: pointer;
      }
      .runlane {
        position: relative;
        margin-top: 4px;
      }
      .run {
        position: absolute;
        height: 16px;
        border-radius: 5px;
        background: color-mix(in srgb, var(--z-charge) 22%, transparent);
        border: 1px solid color-mix(in srgb, var(--z-charge) 60%, transparent);
        color: var(--z-text);
        font-size: 10.5px;
        line-height: 14px;
        padding: 0 4px;
        overflow: hidden;
        white-space: nowrap;
        text-overflow: ellipsis;
        box-sizing: border-box;
      }
      /* OPDRACHT-externe-laadblokken: a fixed block in its own colour; a dashed edge when the battery waits. */
      .run.flex {
        background: color-mix(in srgb, var(--z-flex) 28%, transparent);
        border-color: color-mix(in srgb, var(--z-flex) 70%, transparent);
      }
      .run.flex.hold {
        border-style: dashed;
      }
      /* OPDRACHT-ui-eigen-geplande-verbruikers: planned by ZEPHYR itself, not a fixed block. */
      .run.flex.own {
        background: color-mix(in srgb, var(--z-own) 28%, transparent);
        border-color: color-mix(in srgb, var(--z-own) 70%, transparent);
      }
      /* A short block (45 min in 48 h) keeps its label readable next to the bar. */
      .run.flex {
        overflow: visible;
        text-overflow: clip;
      }
      .sunlane {
        display: flex;
        align-items: flex-end;
        height: 18px;
        margin-top: 2px;
        border-radius: 3px;
        overflow: hidden;
        background: var(--z-track);
      }
      .sq {
        flex: 1 1 0;
        height: 100%;
        display: flex;
        align-items: flex-end;
      }
      .sq i {
        display: block;
        width: 100%;
        background: var(--z-solar);
      }
      .sq i.fut {
        opacity: 0.55;
      }
      .sq i.over {
        background: var(--z-solar-over);
      }
      .ticks {
        position: relative;
        height: 22px;
      }
      .ticks span {
        position: absolute;
        top: 5px;
        transform: translateX(-50%);
        font-size: 11px;
        color: var(--z-muted);
        white-space: nowrap;
        font-variant-numeric: tabular-nums;
      }
      .ticks span:first-child {
        transform: none;
      }
      .legend {
        display: flex;
        flex-wrap: wrap;
        gap: 8px 16px;
        font-size: 13px;
        color: var(--z-muted);
      }
      .li {
        display: inline-flex;
        align-items: center;
        gap: 6px;
      }
      .sw {
        width: 14px;
        height: 14px;
        border-radius: 3px;
        display: inline-block;
      }
      .line {
        width: 18px;
        border-top: 3px dashed var(--z-text);
        display: inline-block;
      }
      .line.solid {
        border-top-style: solid;
        opacity: 0.7;
      }
      @media (max-width: 700px) {
        .card {
          padding: 16px;
        }
        /* Scroll sideways; the chart starts 2 hours before now (see updated()). */
        .chart {
          min-width: 680px;
        }
        .chart.wide {
          min-width: 1300px;
        }
        /* A dashboard card fits its column: no scrolling. */
        .card.embedded .chart,
        .card.embedded .chart.wide {
          min-width: 0;
        }
      }
    `];
	}
};
V([M({ attribute: !1 })], U.prototype, "missingMarkup", void 0), V([M()], U.prototype, "breakerNames", void 0), V([M({ attribute: !1 })], U.prototype, "view", void 0), V([M({ attribute: !1 })], U.prototype, "uiLang", void 0), V([M()], U.prototype, "locale", void 0), V([M()], U.prototype, "timeZone", void 0), V([M({ type: Boolean })], U.prototype, "narrow", void 0), V([M({ attribute: !1 })], U.prototype, "runs", void 0), V([M({ type: Boolean })], U.prototype, "embedded", void 0), V([M({ attribute: !1 })], U.prototype, "opts", void 0), V([M({ attribute: !1 })], U.prototype, "period", void 0), V([N()], U.prototype, "sel", void 0), V([N()], U.prototype, "fcInfo", void 0), U = V([h("zephyr-prices-plan")], U);
// src/set-meter.ts
function cn(e) {
	let t = e.planner_basis;
	if (t) {
		if (t.source === "manual") return [{ key: "planner_eta_manual" }];
		if (t.source === "default") return [{ key: "planner_eta_default" }];
		let e = t.days ?? 0, n = t.in_kwh ?? null, r = t.source === "meter" ? "planner_eta_meter_window" : "planner_eta_set_window", i = [e > 0 && n != null ? {
			key: r,
			n: e,
			kwh: n
		} : { key: t.source === "meter" ? "planner_eta_meter" : "planner_eta_set_measured" }];
		return t.mixed && i.push({ key: "planner_eta_mixed" }), i;
	}
	let n = [];
	if (e.source === "set") {
		let t = e.days_learned ?? 0;
		t === 1 ? n.push({ key: "planner_eta_set_day" }) : t > 1 && n.push({
			key: "planner_eta_set_days",
			n: t
		});
	} else {
		let t = e.meter_basis?.live_days ?? 0, r = e.meter_basis?.live_in_kwh ?? null;
		n.push(t > 0 ? r == null ? {
			key: "planner_eta_meter_days",
			n: t
		} : {
			key: "planner_eta_meter_window",
			n: t,
			kwh: r
		} : { key: "planner_eta_meter" });
	}
	let r = e.days ?? 0;
	return r === 1 ? n.push({ key: "planner_eta_soc_one" }) : r > 1 && n.push({
		key: "planner_eta_soc",
		n: r
	}), n;
}
function ln(e) {
	let t = (e) => Math.round(e * 100);
	return {
		in: t(e.eta_in),
		out: t(e.eta_out),
		rte: t(e.eta_in * e.eta_out)
	};
}
var un = {
	power_mode: "none",
	power_entity: null,
	power_in_entity: null,
	power_out_entity: null,
	invert: !1,
	energy_in_entity: null,
	energy_out_entity: null
};
function dn(e) {
	return e ? {
		power_mode: e.power_mode ?? "none",
		power_entity: e.power_entity ?? null,
		power_in_entity: e.power_in_entity ?? null,
		power_out_entity: e.power_out_entity ?? null,
		invert: !!e.invert,
		energy_in_entity: e.energy_in_entity ?? null,
		energy_out_entity: e.energy_out_entity ?? null
	} : { ...un };
}
function fn(e) {
	let t = {
		...e,
		power_entity: e.power_mode === "signed" ? e.power_entity : null,
		power_in_entity: e.power_mode === "split" ? e.power_in_entity : null,
		power_out_entity: e.power_mode === "split" ? e.power_out_entity : null,
		invert: e.power_mode === "signed" && e.invert
	};
	return t.power_entity || t.power_in_entity || t.power_out_entity || t.energy_in_entity || t.energy_out_entity ? {
		...t,
		power_mode: t.power_mode
	} : null;
}
function pn(e, t) {
	return JSON.stringify(e) === JSON.stringify(t);
}
var mn = ["W", "kW"], hn = [
	"Wh",
	"kWh",
	"MWh"
];
function gn(e, t) {
	return e ? Object.entries(e).filter(([e, n]) => {
		if (!e.startsWith("sensor.")) return !1;
		let r = n.attributes ?? {}, i = String(r.unit_of_measurement ?? "");
		return t === "power" ? r.device_class === "power" || mn.includes(i) : t === "energy" ? r.device_class === "energy" || hn.includes(i) : r.device_class === "battery" || i === "%";
	}).map(([e, t]) => ({
		id: e,
		name: String(t.attributes?.friendly_name ?? e)
	})).sort((e, t) => e.name.localeCompare(t.name) || e.id.localeCompare(t.id)) : [];
}
function _n(e) {
	return e ? e.ok && !e.issue ? {
		key: "meter.check.power_ok",
		ok: !0
	} : {
		key: `meter.check.power_${e.issue ?? "unavailable"}`,
		ok: e.ok
	} : null;
}
function vn(e) {
	return e ? e.ok && !e.issue ? {
		key: e.history_since ? "meter.check.energy_ok" : "meter.check.energy_ok_looking",
		ok: !0
	} : {
		key: `meter.check.energy_${e.issue ?? "unavailable"}`,
		ok: !1
	} : null;
}
// src/ws-error.ts
var yn = new Set(Object.keys(et.ws_errors ?? {}));
function bn(e, t) {
	let n = e ?? {}, r = typeof n.translation_key == "string" ? n.translation_key : "";
	return r && yn.has(r) ? P(t, `ws_errors.${r}`, n.translation_placeholders ?? {}) : n.message ?? String(e);
}
// src/set-edit.ts
function xn(e, t) {
	let n = (e) => e == null ? "" : String(e).replace(".", t.startsWith("nl") ? "," : ".");
	return {
		min_soc: n(e?.min_soc),
		max_soc: n(e?.max_soc),
		max_charge: n(e?.max_charge),
		max_deliver: n(e?.max_deliver),
		capacity_kwh: n(e?.capacity_override_kwh)
	};
}
function Sn(e) {
	let t = {};
	for (let [n, r] of Object.entries(e)) {
		let e = r.trim().replace(",", ".");
		t[n] = e ? Number(e) : null;
	}
	return t;
}
function Cn(e, t) {
	let n = {}, r = (e, t, n) => e != null && (!Number.isFinite(e) || e < t || e > n);
	return r(e.min_soc, 5, 90) ? n.min_soc = "range_min" : e.min_soc != null && t && e.min_soc <= t.min && (n.min_soc = "above_general"), r(e.max_soc, 50, 100) ? n.max_soc = "range_max" : e.max_soc != null && t && e.max_soc >= t.max ? n.max_soc = "below_general" : e.max_soc != null && e.max_soc < (e.min_soc ?? t?.min ?? 0) + 10 && (n.max_soc = "gap"), r(e.max_charge, 0, 1e4) && (n.max_charge = "range_w"), r(e.max_deliver, 0, 1e4) && (n.max_deliver = "range_w"), r(e.capacity_kwh, .1, 100) && (n.capacity_kwh = "range_kwh"), n;
}
function wn(e, t, n) {
	let r = {};
	"use" in e && n !== (e.use !== !1) && (r.use = n);
	for (let [n, i] of [
		["min_soc", "min_soc"],
		["max_soc", "max_soc"],
		["max_charge", "max_charge"],
		["max_deliver", "max_deliver"],
		["capacity_kwh", "capacity_override_kwh"]
	]) i in e && (t[n] ?? null) !== (e[i] ?? null) && (r[n] = t[n] ?? null);
	return r;
}
var W = class extends j {
	constructor(...e) {
		super(...e), this.others = [], this.uiLang = "en", this.locale = "en", this.draftName = "", this.draftPhase = null, this.draftGroup = null, this.draftCycles = "", this.general = null, this.own = xn(void 0, "en"), this.draftUse = !0, this.draftAcPv = "auto", this.busy = !1, this.editError = null, this.copied = !1, this.draftMeter = dn(null), this.meterOpen = !1, this.forId = null;
	}
	connectedCallback() {
		super.connectedCallback(), window.clearInterval(this.liveTimer), this.liveTimer = window.setInterval(() => void this.reload?.(), 3e3);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), window.clearInterval(this.liveTimer);
	}
	willUpdate(e) {
		e.has("set") && this.set && this.set.id !== this.forId && (this.forId = this.set.id, this.draftName = this.set.name ?? "", this.draftPhase = this.set.phase ?? null, this.draftGroup = this.set.group ?? null, this.draftMeter = dn(this.set.meter), this.own = xn(this.set, this.locale), this.draftUse = this.set.use !== !1, this.draftAcPv = this.set.ac_pv_inverter ?? "auto", this.meterOpen = !!this.set.meter, this.draftCycles = this.set.cycles_before == null ? "" : String(this.set.cycles_before).replace(".", this.locale.startsWith("nl") ? "," : "."), this.editError = null, this.copied = !1);
	}
	firstUpdated() {
		this.renderRoot.querySelector("#se-name")?.focus();
	}
	tr(e, t = {}) {
		return P(this.uiLang, e, t);
	}
	close() {
		this.dispatchEvent(new CustomEvent("close"));
	}
	renderAcPv(e) {
		if (e.ac_pv_inverter_found == null || !("ac_pv_inverter" in e)) return O;
		let t = this.tr(e.ac_pv_inverter_found ? "sets.acpv.auto_found" : "sets.acpv.auto_none");
		return T`<div class="own">
      <h3>${this.tr("sets.acpv.title")}</h3>
      <span class="seg" role="radiogroup">
        ${[
			"auto",
			"yes",
			"no"
		].map((e) => T`<button
              type="button"
              role="radio"
              aria-checked=${this.draftAcPv === e}
              class=${this.draftAcPv === e ? "on" : ""}
              ?disabled=${this.busy}
              @click=${() => this.draftAcPv = e}
            >
              ${e === "auto" ? t : this.tr(`sets.acpv.${e}`)}
            </button>`)}
      </span>
      <p class="cyhelp muted">${this.tr("sets.acpv.help")}</p>
    </div>`;
	}
	renderOwn(e) {
		if (!("use" in e)) return O;
		let t = Sn(this.own), n = Cn(t, this.general), r = this.general, i = (e, t, i, a) => T`<label for=${`se-${e}`}>${this.tr(`sets.own.${e}`)}</label>
        <div>
          <div class="namebox cycles">
            <input
              id=${`se-${e}`}
              type="text"
              inputmode="decimal"
              placeholder=${i}
              .value=${this.own[e]}
              ?disabled=${this.busy || !this.draftUse}
              @input=${(t) => this.own = {
			...this.own,
			[e]: t.target.value
		}}
            />
            <span class="count">${t}</span>
          </div>
          ${n[e] ? T`<p class="cyhelp err" role="alert">
                  ${this.tr(`sets.own.err_${n[e]}`, {
			min: r?.min ?? "–",
			max: r?.max ?? "–"
		})}
                </p>` : a ? T`<p class="cyhelp muted">${a}</p>` : O}
        </div>`, a = (t.min_soc ?? 0) > 50, o = (t.max_soc ?? 100) < 70;
		return T`<div class="own">
      <h3>${this.tr("sets.own.title")}</h3>
      <label class="use">
        <input
          type="checkbox"
          .checked=${this.draftUse}
          ?disabled=${this.busy}
          @change=${(e) => this.draftUse = e.target.checked}
        />
        <span>
          <b>${this.tr("sets.own.use")}</b>
          <small class="muted"
            >${this.tr(this.draftUse ? "sets.own.use_on" : "sets.own.use_off")}</small
          >
        </span>
      </label>
      ${this.draftUse ? T`<div class="form">
              ${i("min_soc", "%", r ? this.tr("sets.own.general", { v: r.min }) : "", a ? this.tr("sets.own.firmware_range") : void 0)}
              ${"max_soc" in e ? i("max_soc", "%", r ? this.tr("sets.own.general", { v: r.max }) : "", this.tr(o ? "sets.own.firmware_range" : "sets.own.soc_help")) : O}
              ${i("max_charge", "W", this.tr("sets.own.as_set"))}
              ${i("max_deliver", "W", this.tr("sets.own.as_set"))}
              ${"capacity_override_kwh" in e ? i("capacity_kwh", "kWh", e.capacity_auto_kwh ? this.tr("sets.own.auto", { v: String(e.capacity_auto_kwh).replace(".", this.locale.startsWith("nl") ? "," : ".") }) : "") : O}
            </div>` : O}
    </div>`;
	}
	cyclesValue() {
		let e = this.draftCycles.trim().replace(",", ".");
		if (!e) return null;
		let t = Number(e);
		return Number.isFinite(t) && t >= 0 && t <= 1e5 ? t : NaN;
	}
	async saveEdit() {
		if (!this.set || !this.save) return;
		let e = this.cyclesValue();
		if (Number.isNaN(e)) return;
		let t = Sn(this.own);
		if (!Object.keys(Cn(t, this.general)).length) {
			this.busy = !0, this.editError = null;
			try {
				await this.save([{
					id: this.set.id,
					name: this.draftName.trim() || null,
					phase: this.draftPhase,
					group: this.draftGroup,
					..."cycles_before" in this.set ? { cycles_before: e } : {},
					...wn(this.set, t, this.draftUse),
					..."ac_pv_inverter" in this.set && this.draftAcPv !== (this.set.ac_pv_inverter ?? "auto") ? { ac_pv_inverter: this.draftAcPv } : {},
					..."meter" in this.set && this.meterChanged() ? { meter: fn(this.draftMeter) } : {}
				}]), await this.reload?.(), this.close();
			} catch (e) {
				this.editError = bn(e, this.uiLang);
			} finally {
				this.busy = !1;
			}
		}
	}
	meterChanged() {
		return !pn(fn(this.draftMeter), fn(dn(this.set?.meter)));
	}
	powerLineFor(e, t) {
		let n = _n(e);
		return n && e?.issue === "sign" && t ? {
			...n,
			key: "meter.check.power_sign_off"
		} : n;
	}
	setMeter(e) {
		this.draftMeter = {
			...this.draftMeter,
			...e
		};
	}
	sensorSelect(e, t, n, r) {
		let i = gn(this.states, t);
		return n && !i.some((e) => e.id === n) && i.unshift({
			id: n,
			name: n
		}), T`<select
      id=${e}
      class="sensor"
      ?disabled=${this.busy}
      @change=${(e) => r(e.target.value || null)}
    >
      <option value="" ?selected=${!n}>
        ${this.tr(t === "soc" ? "meter.none" : "meter.choose")}
      </option>
      ${i.map((e) => T`<option value=${e.id} ?selected=${e.id === n}>
            ${e.name}
          </option>`)}
    </select>`;
	}
	checkLine(e, t, n) {
		return n ? T`<p class="mline">${this.tr("meter.check.save_first")}</p>` : e ? T`<p class="mline ${e.ok ? "ok" : "warn"}">
      ${e.ok ? "✓ " : ""}${this.tr(e.key, t)}
    </p>` : O;
	}
	renderMeter(e) {
		if (!("meter" in e)) return O;
		let t = this.draftMeter, n = dn(e.meter), i = e.meter?.check ?? {}, a = i.power, o = (e) => e == null ? "–" : l(e, this.locale), s = {
			meter: o(a?.meter_w),
			set: o(a?.set_w),
			pct: a?.diff_pct ?? "–"
		}, c = t.power_mode !== n.power_mode || t.power_entity !== n.power_entity || t.power_in_entity !== n.power_in_entity || t.power_out_entity !== n.power_out_entity, u = (e) => ({ since: e ? r(this.locale, {
			day: "numeric",
			month: "short",
			year: "numeric"
		}).format(new Date(e)) : "" });
		return T`<details
      class="meter"
      ?open=${this.meterOpen}
      @toggle=${(e) => this.meterOpen = e.target.open}
    >
      <summary>
        <span>${this.tr("meter.title")}</span>
        ${e.meter ? T`<span class="badge">${this.tr("meter.on")}</span>` : O}
      </summary>
      <p class="hint">${this.tr("meter.intro")}</p>
      <div class="form">
        <span class="lab">${this.tr("meter.power")}</span>
        <div class="seg" role="group" aria-label=${this.tr("meter.power")}>
          ${[
			"none",
			"signed",
			"split"
		].map((e) => T`<button
                type="button"
                class=${t.power_mode === e ? "on" : ""}
                aria-pressed=${t.power_mode === e ? "true" : "false"}
                ?disabled=${this.busy}
                @click=${() => this.setMeter({ power_mode: e })}
              >
                ${this.tr(`meter.mode_${e}`)}
              </button>`)}
        </div>
        ${t.power_mode === "signed" ? T`<label for="sm-power"
                  >${this.tr("meter.power_entity")}</label
                >
                <div>
                  ${this.sensorSelect("sm-power", "power", t.power_entity, (e) => this.setMeter({ power_entity: e }))}
                  ${this.checkLine(this.powerLineFor(a, n.invert), s, c)}
                  <label class="check">
                    <input
                      type="checkbox"
                      .checked=${t.invert}
                      ?disabled=${this.busy}
                      @change=${(e) => this.setMeter({ invert: e.target.checked })}
                    />
                    ${this.tr("meter.invert_label")}
                  </label>
                </div>` : O}
        ${t.power_mode === "split" ? T`<label for="sm-pin">${this.tr("meter.power_in")}</label>
                <div>
                  ${this.sensorSelect("sm-pin", "power", t.power_in_entity, (e) => this.setMeter({ power_in_entity: e }))}
                </div>
                <label for="sm-pout">${this.tr("meter.power_out")}</label>
                <div>
                  ${this.sensorSelect("sm-pout", "power", t.power_out_entity, (e) => this.setMeter({ power_out_entity: e }))}
                  ${this.checkLine(this.powerLineFor(a, n.invert), s, c)}
                </div>` : O}
        <label for="sm-ein">${this.tr("meter.energy_in")}</label>
        <div>
          ${this.sensorSelect("sm-ein", "energy", t.energy_in_entity, (e) => this.setMeter({ energy_in_entity: e }))}
          ${t.energy_in_entity ? this.checkLine(vn(i.energy_in), u(i.energy_in?.history_since), t.energy_in_entity !== n.energy_in_entity) : O}
        </div>
        <label for="sm-eout">${this.tr("meter.energy_out")}</label>
        <div>
          ${this.sensorSelect("sm-eout", "energy", t.energy_out_entity, (e) => this.setMeter({ energy_out_entity: e }))}
          ${t.energy_out_entity ? this.checkLine(vn(i.energy_out), u(i.energy_out?.history_since), t.energy_out_entity !== n.energy_out_entity) : O}
        </div>
      </div>
    </details>`;
	}
	showGroup() {
		return this.draftGroup || this.set?.group ? !0 : this.draftPhase ? this.others.some((e) => !e.phase || e.phase === this.draftPhase) : this.others.length > 0;
	}
	renderGroup() {
		return T`<span class="lab">${this.tr("sets.group")}</span>
      <div>
        <div class="seg" role="group" aria-label=${this.tr("sets.group")}>
          ${[
			null,
			"A",
			"B",
			"C",
			"D"
		].map((e) => T`<button
                type="button"
                class=${this.draftGroup === e ? "on" : ""}
                aria-pressed=${this.draftGroup === e ? "true" : "false"}
                ?disabled=${this.busy}
                @click=${() => this.draftGroup = e}
              >
                ${e ?? this.tr("sets.group_by_phase")}
              </button>`)}
        </div>
        <p class="hint">
          ${this.tr(this.draftGroup ? "sets.group_hint_own" : "sets.group_hint_phase", { group: this.draftGroup ?? "" })}
        </p>
      </div>`;
	}
	render() {
		let e = this.set;
		if (!e) return T``;
		let t = kn(e, this.uiLang);
		return T`<div
      class="overlay"
      @click=${(e) => {
			e.target === e.currentTarget && !this.busy && this.close();
		}}
      @keydown=${(e) => {
			e.key === "Escape" && !this.busy && this.close();
		}}
    >
      <div
        class="dialog card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="se-title"
      >
        <div class="head">
          <h2 id="se-title">${this.tr("sets.edit_title", { name: t })}</h2>
          <button
            type="button"
            class="x"
            aria-label=${this.tr("sets.close")}
            @click=${() => this.close()}
          >
            ×
          </button>
        </div>
        <div class="form">
          <label for="se-name">${this.tr("sets.name")}</label>
          <div class="namebox">
            <input
              id="se-name"
              type="text"
              maxlength="30"
              placeholder=${this.tr("sets.set", { n: e.number })}
              .value=${this.draftName}
              ?disabled=${this.busy}
              @input=${(e) => this.draftName = e.target.value}
            />
            <span class="count">${this.draftName.length}/30</span>
          </div>
          <span class="lab">${this.tr("sets.phase")}</span>
          <div class="seg" role="group" aria-label=${this.tr("sets.phase")}>
            ${[
			"L1",
			"L2",
			"L3",
			null
		].map((e) => T`<button
                  type="button"
                  class=${this.draftPhase === e ? "on" : ""}
                  aria-pressed=${this.draftPhase === e ? "true" : "false"}
                  ?disabled=${this.busy}
                  @click=${() => this.draftPhase = e}
                >
                  ${e ?? this.tr("sets.phase_dont_know")}
                </button>`)}
          </div>
          ${this.showGroup() ? this.renderGroup() : O}
          ${"cycles_before" in e ? T`<label for="se-cycles"
                    >${this.tr("sets.cycles_before")}</label
                  >
                  <div>
                    <div class="namebox cycles">
                      <input
                        id="se-cycles"
                        type="text"
                        inputmode="decimal"
                        placeholder="0"
                        .value=${this.draftCycles}
                        ?disabled=${this.busy}
                        aria-describedby="se-cycles-help"
                        @input=${(e) => this.draftCycles = e.target.value}
                      />
                    </div>
                    ${Number.isNaN(this.cyclesValue()) ? T`<p class="cyhelp err" role="alert">
                            ${this.tr("sets.cycles_before_bad")}
                          </p>` : T`<p class="cyhelp muted" id="se-cycles-help">
                            ${this.tr("sets.cycles_before_help")}
                          </p>`}
                  </div>` : O}
        </div>
        ${this.renderAcPv(e)} ${this.renderOwn(e)} ${this.renderMeter(e)}
        <div class="ident">
          <h3>${this.tr("sets.recognise")}</h3>
          ${e.read_only_elsewhere ? T`<p class="infoline" role="note">
                  ${this.tr("sets.read_only_elsewhere")}
                </p>` : O}
          <dl>
            <dt>${this.tr("sets.model")}</dt>
            <dd>
              ${e.model}${e.packs.length ? ` · ${this.tr(e.packs.length === 1 ? "sets.packs_1" : "sets.packs_n", { n: e.packs.length })}` : ""}
            </dd>
            <dt>${this.tr("sets.serial")}</dt>
            <dd>
              <span class="mono">${e.serial ?? "–"}</span>
              ${e.serial ? T`<button
                      type="button"
                      class="small ghost"
                      @click=${async () => {
			try {
				await navigator.clipboard.writeText(e.serial ?? ""), this.copied = !0;
			} catch {
				this.copied = !1;
			}
		}}
                    >
                      ${this.tr(this.copied ? "sets.copied" : "sets.copy")}
                    </button>` : O}
            </dd>
            <dt>${this.tr("sets.ip")}</dt>
            <dd class="mono">${e.host ?? "–"}</dd>
            <dt>${this.tr("sets.power_now")}</dt>
            <dd>
              <b
                >${e.power_w === null ? "–" : l(e.power_w, this.locale)}</b
              >
              <span class="live"><i></i>${this.tr("sets.live")}</span>
            </dd>
          </dl>
          <p class="muted small">${this.tr("sets.recognise_help")}</p>
        </div>
        ${this.editError ? T`<p class="err" role="alert">${this.editError}</p>` : O}
        <div class="actions">
          <button
            type="button"
            class="ghost"
            ?disabled=${this.busy}
            @click=${() => this.close()}
          >
            ${this.tr("sets.cancel")}
          </button>
          <button
            type="button"
            class="primary"
            ?disabled=${this.busy || Number.isNaN(this.cyclesValue())}
            @click=${() => void this.saveEdit()}
          >
            ${this.tr("sets.save")}
          </button>
        </div>
      </div>
    </div>`;
	}
	static {
		this.styles = b`
    .infoline {
      margin: 0 0 10px;
      padding: 8px 12px;
      border-radius: 10px;
      background: rgba(59, 167, 196, 0.1);
      font-size: 0.85rem;
      line-height: 1.45;
    }
    details.meter {
      margin-top: 16px;
      border: 1px solid var(--divider-color, #2b312e);
      border-radius: 12px;
      padding: 10px 14px;
    }
    details.meter summary {
      cursor: pointer;
      font-weight: 600;
      display: flex;
      gap: 8px;
      align-items: center;
    }
    details.meter .badge {
      font-size: 0.75rem;
      font-weight: 500;
      padding: 1px 8px;
      border-radius: 999px;
      background: rgba(95, 192, 139, 0.15);
      color: #5fc08b;
    }
    details.meter .form {
      margin-top: 8px;
    }
    select.sensor {
      width: 100%;
      max-width: 420px;
      padding: 7px 8px;
      border-radius: 8px;
      border: 1px solid var(--divider-color, #333a37);
      background: var(--card-background-color, #202523);
      color: inherit;
      font: inherit;
    }
    .mline {
      margin: 4px 0 0;
      font-size: 0.8rem;
      opacity: 0.8;
    }
    .mline.ok {
      color: #5fc08b;
      opacity: 1;
    }
    .mline.warn {
      color: #e0a64a;
      opacity: 1;
    }
    label.check {
      display: flex;
      gap: 6px;
      align-items: center;
      font-size: 0.85rem;
      margin-top: 6px;
    }
    .sub {
      display: block;
      font-size: 0.78rem;
      opacity: 0.65;
      font-weight: 400;
    }
    .hint {
      margin: 4px 0 0;
      color: var(--z-muted);
      font-size: 12.5px;
    }
    :host {
      color: var(--z-text);
      font-family: var(--z-font);
    }
    .card {
      padding: 20px 24px;
      border: 1px solid var(--z-border);
      border-radius: 16px;
      background: var(--z-card);
    }
    .head {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 8px 12px;
    }
    h2 {
      font-family: var(--z-font-head);
      font-size: 20px;
    }
    .muted {
      color: var(--z-muted);
      font-size: 13px;
    }
    .small {
      font-size: 12px;
    }
    .overlay {
      position: fixed;
      inset: 0;
      z-index: 10;
      display: grid;
      place-items: center;
      padding: 16px;
      background: rgb(0 0 0 / 55%);
    }
    .dialog {
      width: min(560px, 100%);
      max-height: calc(100vh - 32px);
      overflow: auto;
    }
    .dialog h2 {
      margin: 0;
    }
    .dialog .x {
      border: 0;
      background: none;
      color: var(--z-muted);
      font-size: 22px;
      cursor: pointer;
    }
    .form,
    .ident dl {
      display: grid;
      grid-template-columns: 140px 1fr;
      gap: 12px 14px;
      align-items: center;
      margin: 16px 0 0;
      font-size: 13px;
    }
    .form label,
    .form .lab,
    .ident dt {
      color: var(--z-muted);
    }
    .ident dd {
      margin: 0;
    }
    .namebox {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 0 10px;
      border: 1px solid var(--z-border);
      border-radius: 10px;
      background: var(--z-card);
    }
    .namebox input {
      flex: 1;
      min-width: 0;
      padding: 9px 0;
      border: 0;
      background: none;
      color: var(--z-text);
      font: inherit;
      outline: none;
    }
    .namebox:focus-within {
      border-color: var(--z-charge);
    }
    .toplab {
      align-self: start;
      padding-top: 9px;
    }
    .namebox.cycles {
      width: 120px;
    }
    .namebox.ownin {
      width: 190px;
    }
    .cyhelp {
      margin: 6px 0 0;
      font-size: 13px;
    }
    .cyhelp.err {
      color: var(--z-warn-text);
    }
    .count {
      color: var(--z-muted);
      font-size: 12px;
    }
    .own {
      margin-top: 14px;
      padding-top: 10px;
      border-top: 1px solid var(--divider-color, #333a37);
    }
    .own h3 {
      margin: 0 0 8px;
      font-size: 14px;
    }
    .own label.use {
      display: flex;
      gap: 10px;
      align-items: flex-start;
      margin-bottom: 10px;
      cursor: pointer;
    }
    .own label.use span {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .own label.use small {
      font-size: 12px;
    }
    .seg {
      display: inline-flex;
      flex-wrap: wrap;
      width: fit-content;
      padding: 3px;
      border-radius: 999px;
      background: var(--z-track);
    }
    .seg button {
      min-height: 30px;
      padding: 0 14px;
      border: 0;
      border-radius: 999px;
      background: none;
      color: var(--z-text);
      font: inherit;
      cursor: pointer;
    }
    .seg button.on {
      background: var(--z-text);
      color: var(--z-on-text);
      font-weight: 600;
    }
    .ident {
      margin-top: 16px;
      padding-top: 12px;
      border-top: 1px solid var(--z-border);
    }
    .ident h3 {
      margin: 0;
      color: var(--z-muted);
      font-size: 12px;
      letter-spacing: 0.05em;
      text-transform: uppercase;
    }
    .ident dl {
      gap: 8px 14px;
      margin-top: 8px;
    }
    .mono {
      font-family: ui-monospace, monospace;
    }
    .live {
      margin-left: 8px;
      color: var(--z-muted);
      font-size: 12px;
    }
    .live i {
      display: inline-block;
      width: 7px;
      height: 7px;
      margin-right: 5px;
      border-radius: 50%;
      background: var(--z-export);
    }
    .actions {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 16px;
    }
    .actions button,
    .ident button {
      min-height: 36px;
      padding: 0 14px;
      border: 1px solid var(--z-border);
      border-radius: 10px;
      background: none;
      color: var(--z-text);
      font: inherit;
      cursor: pointer;
    }
    .ident button.small {
      min-height: 26px;
      margin-left: 6px;
      padding: 0 8px;
      font-size: 12px;
    }
    .actions button.primary {
      border-color: var(--z-text);
      background: var(--z-text);
      color: var(--z-on-text);
      font-weight: 600;
    }
    .err {
      color: var(--z-warn-text);
      font-size: 13px;
    }
    @media (max-width: 520px) {
      .form,
      .ident dl {
        grid-template-columns: 1fr;
        gap: 4px;
      }
    }
  `;
	}
};
V([M({ attribute: !1 })], W.prototype, "set", void 0), V([M({ attribute: !1 })], W.prototype, "others", void 0), V([M({ attribute: !1 })], W.prototype, "uiLang", void 0), V([M()], W.prototype, "locale", void 0), V([M({ attribute: !1 })], W.prototype, "save", void 0), V([M({ attribute: !1 })], W.prototype, "states", void 0), V([M({ attribute: !1 })], W.prototype, "reload", void 0), V([N()], W.prototype, "draftName", void 0), V([N()], W.prototype, "draftPhase", void 0), V([N()], W.prototype, "draftGroup", void 0), V([N()], W.prototype, "draftCycles", void 0), V([M({ attribute: !1 })], W.prototype, "general", void 0), V([N()], W.prototype, "own", void 0), V([N()], W.prototype, "draftUse", void 0), V([N()], W.prototype, "draftAcPv", void 0), V([N()], W.prototype, "busy", void 0), V([N()], W.prototype, "editError", void 0), V([N()], W.prototype, "copied", void 0), V([N()], W.prototype, "draftMeter", void 0), V([N()], W.prototype, "meterOpen", void 0), W = V([h("zephyr-set-edit")], W);
// src/raise-limit.ts
function Tn(e, t) {
	let n = [];
	for (let r of e) {
		let e = r.power_limits?.charge;
		r.online && e && e.reported !== null && e.model !== null && e.reported > 0 && e.reported < e.model && n.push({
			id: r.id,
			label: kn(r, t),
			from: e.reported,
			to: e.model
		});
	}
	return n;
}
var G = class extends j {
	constructor(...e) {
		super(...e), this.sets = [], this.uiLang = "nl", this.locale = "nl", this.shadow = !1, this.short = !1, this.busy = !1, this.result = null;
	}
	tr(e, t = {}) {
		return P(this.uiLang, e, t);
	}
	w(e) {
		return c(e, this.locale);
	}
	label() {
		if (this.short) return this.tr("sets.raise.short");
		let e = this.sets.length === 1 ? this.sets[0] : null;
		return e ? this.tr("sets.raise.button_one", {
			set: e.label,
			w: this.w(e.to)
		}) : this.tr("sets.raise.button_many");
	}
	dialog() {
		return this.renderRoot.querySelector("dialog");
	}
	async go() {
		if (!this.raise) return;
		this.busy = !0;
		let e = [];
		try {
			for (let t of this.sets) try {
				await this.raise(t.id), e.push(t.label);
			} catch (e) {
				this.result = {
					ok: !1,
					text: this.tr("sets.raise.failed", {
						set: t.label,
						why: bn(e, this.uiLang)
					})
				};
				return;
			}
			this.result = {
				ok: !0,
				text: this.tr("sets.raise.done", { sets: e.join(", ") })
			};
		} finally {
			this.busy = !1, this.dialog()?.close();
		}
	}
	render() {
		if (this.shadow) return this.sets.length ? T`<p class="muted">${this.tr("sets.raise.shadow")}</p>` : O;
		let e = this.result ? T`<p class=${this.result.ok ? "res ok" : "res bad"} role="status">
          ${this.result.text}
        </p>` : O;
		if (!this.sets.length) return e;
		let t = Math.max(...this.sets.map((e) => e.to));
		return T`<button
        type="button"
        class="raise"
        ?disabled=${this.busy || !this.raise}
        @click=${() => {
			this.result = null, this.dialog()?.showModal();
		}}
      >
        ${this.label()}
      </button>
      ${e}
      <dialog
        aria-labelledby="rl-h"
        @click=${(e) => {
			e.target === e.currentTarget && this.dialog()?.close();
		}}
      >
        <div class="in">
          <h3 id="rl-h">${this.tr("sets.raise.title")}</h3>
          <p>
            ${this.tr(this.sets.length === 1 ? "sets.raise.confirm" : "sets.raise.confirm_many", { w: this.w(t) })}
          </p>
          <ul>
            ${this.sets.map((e) => T`<li>${e.label}: ${this.w(e.from)} → ${this.w(e.to)}</li>`)}
          </ul>
          <div class="btns">
            <button
              type="button"
              class="ghost"
              @click=${() => this.dialog()?.close()}
            >
              ${this.tr("sets.raise.cancel")}
            </button>
            <button
              type="button"
              class="pri"
              ?disabled=${this.busy}
              @click=${() => void this.go()}
            >
              ${this.tr("sets.raise.go")}
            </button>
          </div>
        </div>
      </dialog>`;
	}
	static {
		this.styles = b`
    :host {
      display: block;
    }
    .raise {
      margin-top: 6px;
      min-height: 32px;
      padding: 4px 12px;
      border-radius: 999px;
      border: 1px solid var(--z-warn, #e0a040);
      background: transparent;
      color: var(--z-text);
      font: inherit;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }
    .raise[disabled] {
      opacity: 0.5;
      cursor: default;
    }
    .muted {
      margin: 6px 0 0;
      font-size: 12px;
      color: var(--z-muted);
    }
    .res {
      margin: 6px 0 0;
      font-size: 13px;
    }
    .res.ok {
      color: var(--z-export);
    }
    .res.bad {
      color: var(--z-warn-text);
    }
    dialog {
      padding: 0;
      border: 1px solid var(--z-border);
      border-radius: 14px;
      background: var(--z-card, Canvas);
      color: var(--z-text, CanvasText);
      font-family: var(--z-font, inherit);
      width: min(440px, calc(100vw - 24px));
    }
    dialog::backdrop {
      background: rgba(0, 0, 0, 0.5);
    }
    .in {
      padding: 16px 18px;
    }
    h3 {
      margin: 0 0 6px;
      font-size: 16px;
    }
    p {
      margin: 0;
    }
    ul {
      margin: 8px 0;
      padding-left: 18px;
      font-variant-numeric: tabular-nums;
    }
    .btns {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 10px;
    }
    .btns button {
      min-height: 36px;
      padding: 6px 14px;
      border-radius: 999px;
      font: inherit;
      font-weight: 600;
      cursor: pointer;
    }
    .ghost {
      border: 1px solid var(--z-border);
      background: transparent;
      color: var(--z-text);
    }
    .pri {
      border: 0;
      background: var(--z-text);
      color: var(--z-card);
    }
  `;
	}
};
V([M({ attribute: !1 })], G.prototype, "sets", void 0), V([M({ attribute: !1 })], G.prototype, "uiLang", void 0), V([M()], G.prototype, "locale", void 0), V([M({ type: Boolean })], G.prototype, "shadow", void 0), V([M({ type: Boolean })], G.prototype, "short", void 0), V([M({ attribute: !1 })], G.prototype, "raise", void 0), V([N()], G.prototype, "busy", void 0), V([N()], G.prototype, "result", void 0), G = V([h("zephyr-raise-limit")], G);
// src/sets.ts
function En(e, t) {
	let n = e.filter((e) => e.online).map((e) => e.power_limits?.[t]?.reported).filter((e) => typeof e == "number");
	return n.length ? n.reduce((e, t) => e + t, 0) : null;
}
function Dn(e, t) {
	if (!e) return !1;
	let n = Date.parse(e);
	return Number.isFinite(n) && t - n < 864e5 && t >= n;
}
function On(e) {
	return e.use === !1 ? "unused" : e.online ? e.calibration ? "calibrating" : e.status ?? "standby" : "offline";
}
function kn(e, t) {
	return (e.name ?? "").trim() || P(t, "sets.set", { n: e.number });
}
function An(e) {
	let t = {};
	for (let n of e?.sets ?? []) {
		let e = (n.name ?? "").trim();
		e && (t[n.number] = e);
	}
	return t;
}
function jn(e) {
	let t = (e ?? "").trim();
	return t.length >= 4 ? `…${t.slice(-4)}` : null;
}
function Mn(e) {
	return [
		"L1",
		"L2",
		"L3",
		"?"
	].map((t) => ({
		phase: t,
		sets: e.filter((e) => (e.phase ?? "?") === t)
	})).filter((e) => e.sets.length);
}
function Nn(e) {
	return (e ?? "").replace(/^SolarFlow\s+/i, "").trim() || null;
}
function Pn(e, t) {
	if (!t.online || t.power_w === null || Math.abs(t.power_w) < 100 || e.state !== 0 || Math.abs(e.power_w) >= 10) return 0;
	let n = t.limits?.min ?? 10, r = t.limits?.max ?? 100;
	return t.power_w < 0 ? e.soc > n + 3 ? -1 : 0 : +(e.soc < r - 3);
}
function Fn(e, t, n, r) {
	return e.built_in ? Nn(r) ?? P(n, "sets.built_in") : e.model ? t.filter((t) => t.model === e.model).length > 1 ? `${e.model} ${e.number}` : e.model : P(n, "sets.pack", { n: e.index + 1 });
}
function In(e) {
	return e.efficiency_days == null || e.efficiency_days >= 5;
}
function Ln(e, t) {
	if (e.efficiency_sets === void 0) return {
		key: "eff_set",
		set: e.efficiency,
		n: t
	};
	let n = e.efficiency_sets_n ?? 0;
	return {
		key: n > 0 && n < t ? "eff_set_n" : "eff_set",
		set: e.efficiency_sets,
		n
	};
}
function Rn(e) {
	if (e.efficiency != null && e.standby_w != null) return null;
	switch (e.power_sensor) {
		case "off": return "eff_power_off";
		case "no_statistics": return "eff_power_wait";
		case "ok": return e.efficiency == null || e.meter !== !1 && e.standby_w == null ? "eff_power_wait" : null;
		case "missing": return "eff_power_missing";
		default: return null;
	}
}
function zn(e, t) {
	let n = Math.max(.5, ...e.map((e) => Math.max(e.solar_battery + e.grid_battery, e.battery_house + e.battery_grid))), r = (e) => Math.round(Math.max(e, 0) / n * t * 10) / 10;
	return e.map((e) => ({
		solar: r(e.solar_battery),
		grid: r(e.grid_battery),
		house: r(e.battery_house),
		export: r(e.battery_grid)
	}));
}
function Bn(e) {
	return e == null || Number.isNaN(e) ? null : e < 20 ? "low" : e < 50 ? "mid" : "good";
}
function Vn(e) {
	return e == null || Number.isNaN(e) ? null : e < 5 ? "cold" : e < 45 ? "normal" : e < 50 ? "warm" : "hot";
}
function Hn(e) {
	return `width:${e}%;background:linear-gradient(90deg,var(--z-soc-low,#e06c6c) 0%,var(--z-soc-low,#e06c6c) 10%,var(--z-soc-mid,#e3c45a) 35%,var(--z-soc-good,#5fb37f) 65%,var(--z-soc-good,#5fb37f) 100%);background-size:${100 / Math.max(e, 1) * 100}% 100%`;
}
var Un = (e) => e <= 30 ? "good" : e <= 100 ? "balancing" : "imbalance";
function Wn(e, t) {
	return e.online ? e.off ? t(e.off === 1 ? "sets.one_off" : "sets.some_off", {
		n: e.packs,
		off: e.off
	}) : t("sets.all_online", { n: e.packs }) : t("sets.some_offline", { n: e.packs });
}
function Gn(e) {
	let t = e.flatMap((e) => e.packs), n = t.map((e) => e.soc), r = e.map((e) => e.enclosure_temp).filter((e) => e !== null), i = null;
	for (let e of t) e.cell_judged && e.cell_delta_mv !== null && e.cell_status !== null && (!i || e.cell_delta_mv > i.mv) && (i = {
		pack: e,
		mv: e.cell_delta_mv,
		status: e.cell_status
	});
	let a = null, o = t[0]?.history.map((e) => e.day) ?? [];
	for (let e = o.length - 1; e >= 0 && !a; e--) {
		let n = t.map((t) => t.history[e]?.max_mv).filter((e) => e != null);
		if (n.length) {
			let t = Math.max(...n);
			a = {
				day: o[e],
				mv: t,
				status: Un(t)
			};
		}
	}
	let s = null;
	for (let e of t) {
		let t = e.history.filter((e) => e.status === "imbalance");
		if (!t.length) continue;
		let n = t[t.length - 1];
		(!s || t.length > s.days) && (s = {
			pack: e,
			days: t.length,
			lastDay: n.day,
			mv: n.max_mv
		});
	}
	let c = [], l = null;
	for (let e of t) {
		let t = e.history[e.history.length - 1];
		for (let n of [
			t?.low_mv,
			t?.high_mv,
			t?.max_mv,
			e.cell_delta_mv
		]) n != null && c.push(n);
		t?.max_mv !== null && t?.max_mv !== void 0 && (l = Math.max(l ?? 0, t.max_mv));
	}
	let u = i?.mv ?? null, d = l === null && u === null ? null : Math.max(l ?? 0, u ?? 0), f = c.length ? {
		low: Math.min(...c),
		high: Math.max(...c),
		status: d === null ? null : Un(d)
	} : null, p = t.some((e) => e.history.some((e) => e.max_mv !== null));
	return {
		packs: t.length,
		online: e.every((e) => e.online || e.use === !1),
		off: e.filter((e) => e.use === !1).length,
		socMin: n.length ? Math.min(...n) : null,
		socMax: n.length ? Math.max(...n) : null,
		inverter: r.length ? Math.max(...r) : null,
		now: i,
		lastDay: a,
		imbalance: s,
		today: f,
		notFull: !i && !p,
		offline: e.filter((e) => !e.online)
	};
}
var K = class extends j {
	constructor(...e) {
		super(...e), this.uiLang = "en", this.locale = "en", this.timeZone = "UTC", this.admin = !1, this.general = null, this.shadow = !1, this.openSet = null, this.ogError = {}, this.limitTip = null, this.editing = null;
	}
	openEdit(e) {
		this.editing = e.id;
	}
	tr(e, t = {}) {
		return P(this.uiLang, e, t);
	}
	num(e, t = 0) {
		return i(this.locale, {
			minimumFractionDigits: t,
			maximumFractionDigits: t
		}).format(e);
	}
	render() {
		let e = this.view;
		if (!e) return T`<div class="card skeleton" aria-hidden="true"></div>`;
		if (!e.sets.length) return T`<section class="card">
        <p class="text">${this.tr("sets.none")}</p>
      </section>`;
		let t = Gn(e.sets), n = e.sets.length > 1, r = n ? e.sets.find((e) => e.id === this.openSet) : void 0, i = e.sets.find((e) => e.id === this.editing);
		return T`
      ${this.renderSummary(t)} ${this.renderBreaker()}
      ${n ? T`${this.renderPhases(e.sets)}
              ${this.renderTotal(e.sets, e.together)}
              <div class="grid">
                ${e.sets.map((e) => this.renderCompact(e))}
              </div>
              ${r ? T`<div class="row">
                      ${this.renderSet(r, e.sets.length)}
                      ${this.renderPacks(r)}
                    </div>` : O}` : e.sets.map((t) => T`<div class="row">
                  ${this.renderSet(t, e.sets.length)} ${this.renderPacks(t)}
                </div>`)}
      ${this.days ? this.renderDays(this.days) : O}
      ${this.days ? this.renderSetEfficiency(this.days) : O}
      ${e.sets.length === 1 ? this.renderActivity(e) : O}
      ${i ? T`<zephyr-set-edit
              .set=${i}
              .others=${e.sets.filter((e) => e.id !== i.id)}
              .uiLang=${this.uiLang}
              .locale=${this.locale}
              .save=${this.save}
              .reload=${this.reload}
              .states=${this.states}
              .general=${this.general}
              @close=${() => this.editing = null}
            ></zephyr-set-edit>` : O}
    `;
	}
	stat(e, t, n = null) {
		return T`<div class="stat">
      <span class="cap">${e}</span
      ><span class="value ${n ? `t-${n}` : ""}">${t}</span>
    </div>`;
	}
	renderSummary(e) {
		let t = e.today, n = t ? `${t.low === t.high ? this.num(t.high) : `${this.num(t.low)}–${this.num(t.high)}`} mV${t.status ? ` · ${this.tr(`sets.cell.${t.status}`)}` : ""}` : "–";
		return T`<section
      class="card summary"
      aria-label=${this.tr("sets.summary")}
    >
      ${this.stat(this.tr("sets.batteries"), Wn(e, (e, t) => this.tr(e, t)))}
      ${this.stat(this.tr("sets.soc_spread"), e.socMin === null ? "–" : e.socMin === e.socMax ? d(e.socMin, this.locale) : `${this.num(e.socMin)}–${d(e.socMax, this.locale)}`, Bn(e.socMin))}
      ${this.stat(this.tr("sets.inverter"), e.inverter === null ? "–" : `${this.num(e.inverter)} °C`, Vn(e.inverter))}
      ${this.stat(this.tr("sets.cell_spread_today"), n)}
      ${this.view?.distributor_rank && (this.view.sets.length ?? 0) > 1 ? this.stat(this.tr("sets.rank"), this.tr("sets.rank_v", {
			deliver: this.view.distributor_rank.deliver.join(", "),
			charge: this.view.distributor_rank.charge.join(", ")
		})) : O}
      ${this.view?.sets.some((e) => e.calibration) ? this.stat(this.tr("sets.cal_stat"), this.tr("sets.cal_stat_v", { until: f(this.view.sets.find((e) => e.calibration).calibration.until, this.locale, this.timeZone) }), "warm") : O}
    </section>`;
	}
	renderName(e, t) {
		let n = kn(e, this.uiLang), r = this.admin && this.save ? T`<button
            type="button"
            class="pen"
            aria-label=${this.tr("sets.edit_aria", { name: n })}
            @click=${(t) => {
			t.stopPropagation(), this.openEdit(e);
		}}
          >
            ✎
          </button>` : O;
		return t === "h2" ? T`<h2 class="nm">${n} ${r}</h2>` : T`<h3 class="nm">${n} ${r}</h3>`;
	}
	renderId(e) {
		let t = jn(e.serial);
		return T`${e.model}${t ? ` · ${t}` : ""} ·
    ${this.badge(e.phase ?? null)}`;
	}
	badge(e) {
		let t = e ?? "?";
		return T`<span class="ph ${t === "?" ? "unk" : t}"
      >${t === "?" ? this.tr("sets.phase_unknown") : t}</span
    >`;
	}
	renderRaise(e) {
		let t = Tn([e], this.uiLang);
		return !t.length || !this.admin ? O : T`<div class="raiseline">
      <span class="warnl"
        >${this.tr("sets.raise.line", {
			w: c(t[0].from, this.locale),
			model: c(t[0].to, this.locale)
		})}</span
      >
      <zephyr-raise-limit
        short
        .sets=${t}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        ?shadow=${this.shadow}
        .raise=${this.raiseCharge}
      ></zephyr-raise-limit>
    </div>`;
	}
	renderCeiling(e) {
		let t = e.charge_ceiling, n = t?.learned_charge_max_w;
		if (n == null) return O;
		let r = e.power_limits?.charge.reported ?? null, i = new Set(t?.hits.map((e) => e.day)).size;
		return T`<div
      class="ceiling"
      title=${this.tr("sets.ceiling_title", {
			n: t?.hits.length ?? 0,
			days: i,
			w: c(n, this.locale)
		})}
    >
      ${this.tr("sets.ceiling", { w: c(n, this.locale) })}
      <span class="muted"
        >${r === null ? this.tr("sets.ceiling_learned") : this.tr("sets.ceiling_limit", { limit: c(r, this.locale) })}</span
      >
    </div>`;
	}
	renderLimits(e) {
		let t = e.power_limits;
		if (!t || (this.view?.sets.length ?? 0) < 2) return this.renderBlocked(e);
		let n = this.limitTip === e.id, r = e.limit_previous, i = Dn(e.limit_changed_at, Date.now()) && r, a = (r) => {
			let i = t[r];
			if (i.reported === null) return O;
			let a = i.model !== null && i.reported > 0 && i.reported < i.model;
			return T`<span class=${i.reported === 0 ? "lim zero" : "lim"}
        >${this.tr(`sets.max_${r}`, { w: c(i.reported, this.locale) })}${a ? T` <span class="muted"
                  >${this.tr("sets.model_max", { w: c(i.model, this.locale) })}</span
                >
                <button
                  type="button"
                  class=${n ? "info on" : "info"}
                  aria-expanded=${n ? "true" : "false"}
                  aria-label=${this.tr("sets.limits_more")}
                  @click=${(t) => {
				t.stopPropagation(), this.limitTip = n ? null : e.id;
			}}
                >
                  i
                </button>` : O}</span
      >`;
		};
		return T`<div class="limits">
      ${a("charge")} ${a("deliver")}
      ${n ? T`<p class="more" role="note">
              ${this.tr("sets.limits_lower", { w: c(t.charge.reported ?? t.deliver.reported, this.locale) })}
            </p>` : O}
      ${this.renderBlocked(e)}
      ${i ? T`<span class="muted small"
              >${["charge", "deliver"].filter((e) => r?.[e] != null).map((t) => this.tr(`sets.limit_changed_${t}`, {
			time: f(e.limit_changed_at, this.locale, this.timeZone),
			w: c(r?.[t], this.locale)
		})).join(" · ")}</span
            >` : O}
    </div>`;
	}
	renderBlocked(e) {
		let t = e.power_limits;
		if (!t) return O;
		let n = ["charge", "deliver"].filter((e) => t[e].reported === 0);
		return n.length ? T`${n.map((e) => T`<span class="warnl">${this.tr(`sets.blocked_${e}`)}</span>`)}` : O;
	}
	renderBreaker() {
		let e = this.sharedBreaker, t = e?.sensors_w ? Object.values(e.sensors_w) : [];
		if (!e || !e.consumers.length && !t.length) return O;
		let n = e.consumers.length ? e.consumers.map((e) => e.name).join(", ") : this.tr("sets.breaker_sensors"), r = e.consumers.length ? e.consumers.reduce((e, t) => e + t.w, 0) : t.reduce((e, t) => e + Math.max(0, t), 0), i = Object.values(e.charge_room_w), a = i.length ? Math.min(...i) : e.cap_w, o = e.consumers.filter((e) => e.stale);
		return T`<section
      class="card phases breaker ${e.limiting ? "limiting" : ""}"
    >
      <span
        >${e.limiting ? this.tr("sets.breaker_limiting", {
			names: n,
			w: c(r, this.locale),
			room: c(Math.max(0, a), this.locale)
		}) : this.tr("sets.breaker_calm", {
			names: n,
			w: c(r, this.locale)
		})}</span
      >
      ${o.map((e) => T`<span class="fuse warn"
            >${this.tr("sets.breaker_stale", { name: e.name })}</span
          >`)}
    </section>`;
	}
	renderTotal(e, t) {
		let n = t ? t.charge_w : En(e, "charge"), r = t ? t.deliver_w : En(e, "deliver");
		if (n === null && r === null) return O;
		let i = this.fuseGroups ?? [];
		return T`<section class="card phases total">
      <b>${this.tr("sets.together")}</b>
      <span
        >${this.tr("sets.max_charge", { w: n === null ? "–" : c(n, this.locale) })}
        ·
        ${this.tr("sets.max_deliver", { w: r === null ? "–" : c(r, this.locale) })}</span
      >
      ${i.map((e) => T`<span class="fuse">${this.fuseText(e)}</span>`)}
    </section>`;
	}
	fuseText(e) {
		let [t, n] = e.name.split(":"), r = t === "group" ? this.tr("sets.fuse_group", { group: n }) : t === "phase" && n && n !== "?" ? this.tr("sets.fuse_phase", { phase: n }) : t === "phase" ? this.tr("sets.fuse_unknown") : this.tr("sets.fuse_all");
		return this.tr(e.default ? "sets.fuse_capped_default" : "sets.fuse_capped", {
			w: c(e.cap_w, this.locale),
			a: e.fuse_a,
			where: r,
			sets: e.sets.map((e) => {
				let t = this.view?.sets.find((t) => t.number === e);
				return t ? kn(t, this.uiLang) : String(e);
			}).join(" + ")
		});
	}
	renderPhases(e) {
		let t = Mn(e), n = t.some((e) => e.phase === "?");
		return T`<section
      class="card phases"
      aria-label=${this.tr("sets.phases")}
    >
      <b>${this.tr("sets.phases")}</b>
      ${t.map((e) => T`<span class="pg"
            >${this.badge(e.phase === "?" ? "?" : e.phase)}
            ${e.sets.map((e) => kn(e, this.uiLang)).join(", ")}</span
          >`)}
      ${n ? T`<span class="warn">${this.tr("sets.phase_unknown_note")}</span>` : O}
    </section>`;
	}
	renderCompact(e) {
		let t = On(e), n = this.openSet === e.id, r = () => this.openSet = n ? null : e.id;
		return T`<article
      class=${`card compact${n ? " open" : ""}${e.online && e.use !== !1 ? "" : " off"}`}
      role="button"
      tabindex="0"
      aria-expanded=${n ? "true" : "false"}
      @click=${r}
      @keydown=${(e) => {
			(e.key === "Enter" || e.key === " ") && (e.preventDefault(), r());
		}}
    >
      <div class="head">
        <div>
          ${this.renderName(e, "h3")}
          <span class="muted idl">${this.renderId(e)}</span>
        </div>
        <span class="heads"
          >${this.renderPref(e)}<span class="chip ${t}"
            >${this.tr(`sets.status.${t}`)}</span
          ></span
        >
      </div>
      <div class="crow">
        <span class="csoc t-${Bn(e.soc) ?? "none"}"
          >${e.soc === null ? "–" : d(e.soc, this.locale)}</span
        >
        <span class="muted"
          >${e.power_w === null ? "–" : l(e.power_w, this.locale)}</span
        >
        ${this.renderAsked(e)}
        <span class="muted cmeta"
          >${this.tr(e.packs.length === 1 ? "sets.packs_1" : "sets.packs_n", { n: e.packs.length })}${e.capacity_kwh ? ` · ${u(e.capacity_kwh, this.locale)}` : ""}${e.enclosure_temp === null ? "" : ` · ${this.num(e.enclosure_temp)} °C`}</span
        >
      </div>
      <div class="bar thin" aria-hidden="true">
        <div class="fill" style=${Hn(e.soc ?? 0)}></div>
      </div>
      ${this.renderCalibration(e, !0)} ${this.renderBlocked(e)}
      ${this.renderDistBlocked(e)} ${this.renderCeiling(e)}
      ${this.renderRaise(e)}
      ${e.distributor?.learned_start_s ? T`<p class="cstart muted">
              ${this.tr("sets.start_time")}:
              ${this.tr("sets.start_time_v", {
			cold: this.num(Math.round(e.distributor.learned_start_s.cold_s ?? 0)),
			awake: this.num(Math.round(e.distributor.learned_start_s.awake_s ?? 0))
		})}
            </p>` : O}
    </article>`;
	}
	renderAsked(e, t = !1) {
		let n = e.distributor;
		if (!n) return O;
		let r = n.setpoint === null || n.setpoint === void 0 ? "–" : l(n.setpoint, this.locale);
		return T`<span class="asked"
      ><i
        class=${n.active ? "dot on" : "dot"}
        title=${this.tr(n.active ? "sets.dist_active" : "sets.dist_rest")}
      ></i
      >${n.setpoint === null || n.setpoint === void 0 ? "" : `${t ? r : this.tr("sets.asked", { w: r })} · `}${this.tr(n.active ? "sets.dist_active" : "sets.dist_rest")}</span
    >`;
	}
	renderDistBlocked(e) {
		let t = e.distributor?.blocked_s ?? 0;
		return t <= 0 ? O : T`<p class="distnote" role="status">
      ${this.tr("sets.dist_blocked", { min: Math.max(1, Math.round(t / 60)) })}
    </p>`;
	}
	renderSet(e, t) {
		let n = e.soc ?? 0, r = On(e), i = (e, t, n = null) => T`<div>
        <dt>${e}</dt>
        <dd class=${n ? `t-${n}` : ""}>${t}</dd>
      </div>`, a = e.last_full ? m(e.last_full, Date.now(), this.timeZone) ? `${this.tr("sets.today")} ${f(e.last_full, this.locale, this.timeZone)}` : p(e.last_full, this.locale, this.timeZone) : this.tr("sets.unknown");
		return T`<article class="card set">
      <div class="head">
        <div>
          ${this.renderName(e, "h2")}
          <span class="muted idl"
            >${this.badge(e.phase ?? null)}${e.packs.length ? ` · ${this.tr(e.packs.length === 1 ? "sets.packs_1" : "sets.packs_n", { n: e.packs.length })}` : ""}${e.capacity_kwh ? ` · ${u(e.capacity_kwh, this.locale)}` : ""}</span
          >
        </div>
        <span class="heads"
          >${this.renderPref(e)}<span class="chip ${r}"
            >${this.tr(`sets.status.${r}`)}</span
          ></span
        >
      </div>
      ${this.renderLimits(e)} ${this.renderCeiling(e)} ${this.renderRaise(e)}
      ${e.soc === null ? T`<p class="text">${this.tr("battery.unknown")}</p>` : T`<div class="big-row">
                <span class="big t-${Bn(n)}"
                  >${d(n, this.locale)}</span
                >
                ${e.energy_kwh !== null && e.capacity_kwh ? T`<span class="muted"
                        >${this.tr("battery.of", {
			energy: u(e.energy_kwh, this.locale),
			capacity: u(e.capacity_kwh, this.locale)
		})}</span
                      >` : O}
              </div>
              <div
                class="bar"
                role="meter"
                aria-valuemin="0"
                aria-valuemax="100"
                aria-valuenow=${Math.round(n)}
                aria-label=${this.tr("battery.title")}
              >
                <div class="fill" style=${Hn(n)}></div>
                ${e.limits?.min == null ? O : T`<div class="mark" style="left:${e.limits.min}%"></div>`}
                ${e.limits?.max == null ? O : T`<div class="mark" style="left:${e.limits.max}%"></div>`}
              </div>`}
      ${this.renderCalibration(e)}
      <dl>
        ${i(this.tr("sets.power"), e.power_w === null ? "–" : l(e.power_w, this.locale))}
        ${e.distributor ? T`<div>
                <dt>${this.tr("sets.asked_label")}</dt>
                <dd>${this.renderAsked(e, !0)}</dd>
              </div>` : O}
        ${e.solar_w ? i(this.tr("sets.solar"), l(e.solar_w, this.locale).replace("+", "")) : O}
        ${i(this.tr("sets.inverter"), e.enclosure_temp === null ? "–" : `${this.num(e.enclosure_temp)} °C`, Vn(e.enclosure_temp))}
        ${i(this.tr("sets.last_full"), a)}
        ${e.switches_today === void 0 ? T`<div
                title=${e.relays_commanded_24h == null ? O : this.tr("sets.switches_tip", { n: e.relays_commanded_24h })}
              >
                <dt>${this.tr("sets.switches")}</dt>
                <dd>
                  ${e.relays_24h == null ? "–" : this.tr("sets.switches_n", { n: e.relays_24h })}
                </dd>
              </div>` : T`<div
                title=${this.tr("sets.switches_today_tip", {
			charge: e.switches_today_by_dir?.to_charge ?? 0,
			deliver: e.switches_today_by_dir?.to_deliver ?? 0,
			own: e.switches_today_commanded ?? 0
		})}
              >
                <dt>${this.tr("sets.switches")}</dt>
                <dd>
                  ${e.switches_today == null ? "–" : this.tr("sets.switches_today_n", { n: e.switches_today })}
                </dd>
              </div>`}
        ${i(this.tr("sets.limits"), e.limits?.min != null && e.limits?.max != null ? `${this.num(e.limits.min)}–${this.num(e.limits.max)} %` : "–")}
        ${e.distributor?.learned_start_s ? i(this.tr("sets.start_time"), this.tr("sets.start_time_v", {
			cold: this.num(Math.round(e.distributor.learned_start_s.cold_s ?? 0)),
			awake: this.num(Math.round(e.distributor.learned_start_s.awake_s ?? 0))
		})) : O}
      </dl>
      ${this.renderShortfall(e)} ${this.renderOffgrid(e)}
      ${this.renderDistBlocked(e)}
      <div class="foot">
        <span>${t >= 6 ? this.tr("sets.max_sets") : ""}</span>
        ${t < 6 ? T`<a class="button" href="/config/integrations/integration/zephyr">${this.tr("sets.add")}</a>` : O}
      </div>
    </article>`;
	}
	renderOffgrid(e) {
		let t = e.offgrid;
		if (!t) return O;
		let n = !!t.pending || !!t.shadow || !e.online, r = t.pending ?? t.mode, i = !t.pending && t.mode !== "off" && (t.power_w ?? 0) > 5, a = t.pending ? this.tr("sets.og.waiting") : t.mode === "off" ? this.tr("sets.og.off_now") : t.power_w === null ? "–" : this.tr("sets.og.power_now", { w: l(t.power_w, this.locale).replace("+", "") }), o = (t) => T`<button
        type="button"
        class=${r === t ? "on" : ""}
        aria-pressed=${r === t ? "true" : "false"}
        ?disabled=${n}
        @click=${() => {
			r !== t && this.setOffgrid && (this.ogError = {
				...this.ogError,
				[e.id]: ""
			}, this.setOffgrid(e.id, t).catch((t) => {
				this.ogError = {
					...this.ogError,
					[e.id]: bn(t, this.uiLang)
				};
			}));
		}}
      >
        ${this.tr(`sets.og.${t}`)}
      </button>`;
		return T`<div class="og">
      <div class="og-row">
        <div>
          <div class="og-title">${this.tr("sets.og.title")}</div>
          <div class="muted og-sub">
            ${t.mode === "eco" && !t.pending ? `${this.tr("sets.og.eco")} · ` : ""}${a}
          </div>
        </div>
        ${this.admin ? T`<div
                class="seg"
                role="group"
                aria-label=${this.tr("sets.og.title")}
              >
                ${o("on")}${o("off")}
              </div>` : T`<span class="chip">${this.tr(`sets.og.${t.mode}`)}</span>`}
      </div>
      ${this.ogError[e.id] ? T`<p class="og-note og-warn" role="alert">
              ${this.ogError[e.id]}
            </p>` : O}
      ${t.failed_at && !t.pending ? T`<p class="og-note og-warn">
              ${this.tr("sets.og.failed", { state: this.tr(`sets.og.${t.mode}`).toLowerCase() })}
            </p>` : O}
      ${t.shadow ? T`<p class="og-note muted">${this.tr("sets.og.shadow")}</p>` : i ? T`<p class="og-note muted">${this.tr("sets.og.awake")}</p>` : O}
    </div>`;
	}
	renderShortfall(e) {
		let t = e.shortfall;
		if (!t) return O;
		let n = (e) => e === null ? "–" : i(this.locale, {
			minimumFractionDigits: 1,
			maximumFractionDigits: 1
		}).format(e / 1e3), r = (e) => [e.inv_temp_max_c === null ? "" : this.tr("sets.sf.inv", { c: this.num(Math.round(e.inv_temp_max_c)) }), e.pack_temp_max_c === null ? "" : this.tr("sets.sf.pack", { c: this.num(Math.round(e.pack_temp_max_c)) })].filter(Boolean).join(", "), a = (e) => e.cause === "heat" ? this.tr("sets.sf.cause_heat", { temps: r(e) }) : e.cause === "pack_low" || e.cause === "pack_imbalance" ? this.tr(`sets.sf.cause_${e.cause}`, {
			min: this.num(Math.round(e.pack_soc_min ?? 0)),
			max: this.num(Math.round(e.pack_soc_max ?? 0))
		}) : this.tr(`sets.sf.cause_${e.cause}`), o = t.active;
		if (o) {
			let t = e.power_w === null ? o.mean_w : Math.abs(e.power_w);
			return T`<div class="sf">
        <div class="sf-title">
          ${this.tr(`sets.sf.now_${o.direction}`, {
				w: n(t),
				limit: n(o.cause === "stuck" && o.asked_w ? o.asked_w : o.limit_w),
				since: f(o.start, this.locale, this.timeZone)
			})}
        </div>
        <div>${a(o)}</div>
        <div class="muted">
          ${this.tr(o.cause === "heat" ? "sets.sf.holds_heat" : "sets.sf.holds")}
        </div>
      </div>`;
		}
		let s = t.periods.at(-1);
		return !t.shortfall_24h || !s ? O : T`<p class="sf-past muted">
      ${this.tr(t.shortfall_24h === 1 ? "sets.sf.past_1" : "sets.sf.past_n", { n: t.shortfall_24h })}
      ${this.tr("sets.sf.last", {
			from: f(s.start, this.locale, this.timeZone),
			until: s.end ? f(s.end, this.locale, this.timeZone) : "…",
			mean: n(s.mean_w),
			limit: n(s.limit_w),
			cause: this.tr(`sets.sf.short_${s.cause}`)
		})}
    </p>`;
	}
	renderPref(e) {
		return !this.view?.sets.some((e) => e.preferred) || this.view.sets.length < 2 ? O : e.preferred ? T`<span class="pref on" title=${this.tr("sets.pref_title")}
          >★ ${this.tr("sets.pref_first")}</span
        >` : T`<span class="pref">${this.tr("sets.pref_after")}</span>`;
	}
	renderCalibration(e, t = !1) {
		let n = e.calibration;
		if (!n) return O;
		let r = Date.parse(n.since), i = Date.parse(n.until), a = i > r ? Math.min(1, Math.max(0, (Date.now() - r) / (i - r))) : 0, o = (e) => f(e, this.locale, this.timeZone);
		return t ? T`<p class="cal small">
        ${this.tr("sets.cal_short", { until: o(n.until) })}
      </p>` : T`<div class="cal" role="status">
      <div class="cal-title">
        ${this.tr("sets.calibrating_since", { since: o(n.since) })}
      </div>
      <div class="cal-bar" aria-hidden="true">
        <div style=${`width:${(a * 100).toFixed(1)}%`}></div>
      </div>
      <div class="cal-ends muted">
        <span>${o(n.since)}</span
        ><span>${this.tr("sets.cal_latest", { until: o(n.until) })}</span>
      </div>
      <p class="muted">${this.tr("sets.cal_what")}</p>
    </div>`;
	}
	renderPacks(e) {
		return e.packs.length ? T`<section
      class="card packs"
      aria-label=${this.tr("sets.in_set")}
    >
      <div class="head">
        <h2>${this.tr("sets.in_set")}</h2>
        <span class="muted">${this.tr("sets.pack_power_note")}</span>
      </div>
      ${e.calibration ? T`<p class="muted calpacks">
              ${this.tr("sets.calibrating_packs")}
            </p>` : O}
      <div class="grid">
        ${e.packs.map((t) => {
			let n = t.cell_status, r = Pn(t, e);
			return T`<div class="pack ${e.online ? "" : "off"}">
            <div class="ph">
              <strong>${Fn(t, e.packs, this.uiLang, e.model)}</strong
              ><span class="muted"
                >${t.capacity_kwh ? u(t.capacity_kwh, this.locale, 2) : this.tr("sets.unknown_type")}</span
              >
            </div>
            <div class="big-row">
              <span class="mid t-${Bn(t.soc)}"
                >${d(t.soc, this.locale)}</span
              >
              ${t.energy_kwh === null ? O : T`<span class="muted">${u(t.energy_kwh, this.locale, 2)}</span>`}
            </div>
            <div class="bar thin">
              <div class="fill" style=${Hn(t.soc)}></div>
            </div>
            <dl>
              <div>
                <dt>${this.tr("sets.power")}</dt>
                <dd>
                  ${l(t.power_w, this.locale)}
                  ${r ? T`<span
                          class="tag imbalance"
                          title=${this.tr(r < 0 ? "sets.pack_idle_deliver" : "sets.pack_idle_charge")}
                          >${this.tr("sets.pack_idle")}</span
                        >` : O}
                </dd>
              </div>
              <div>
                <dt>${this.tr("sets.temp")}</dt>
                <dd class="t-${Vn(t.temp) ?? "none"}">
                  ${t.temp === null ? "–" : `${this.num(t.temp)} °C`}
                </dd>
              </div>
              <div>
                <dt>${this.tr("sets.cells")}</dt>
                <dd>
                  ${t.cell_min_v === null || t.cell_max_v === null ? "–" : `${this.num(t.cell_min_v, 2)}–${this.num(t.cell_max_v, 2)} V`}
                </dd>
              </div>
              <div>
                <dt>${this.tr("sets.cell_delta")}</dt>
                <dd class="delta">
                  ${t.cell_delta_mv === null ? "–" : `${this.num(t.cell_delta_mv)} mV`}
                  ${n ? T`<span class="tag ${n}"
                          >${this.tr(`sets.cell.${n}`)}</span
                        >` : t.cell_delta_mv === null ? O : T`<span
                            class="tag none"
                            title=${this.tr("sets.not_judged_title")}
                            >${this.tr("sets.not_judged")}</span
                          >`}
                </dd>
              </div>
            </dl>
          </div>`;
		})}
      </div>
      <p class="text small">${this.tr("sets.cell_note")}</p>
    </section>` : T``;
	}
	renderSetEfficiency(e) {
		let t = e.week.meter_sets ? e.sets ?? [] : [], n = this.plannerEtaRow();
		if (!t.length && n === O) return O;
		let r = t, i = (e) => e == null ? "–" : d(e * 100, this.locale), a = (e) => e.name || this.tr("sets.set", { n: e.number }), o = e.week, s = (e) => e.efficiency == null || In(e) ? this.tr("sets.eff_set", { set: i(e.efficiency) }) : T`<span
            class="few"
            title=${this.tr("sets.eff_set_few_title", { n: e.efficiency_days ?? 0 })}
            >${this.tr("sets.eff_set_few", {
			set: i(e.efficiency),
			n: e.efficiency_days ?? 0
		})}</span
          >`, c = Ln(o, r.length), l = this.tr(`sets.${c.key}`, {
			set: i(c.set),
			n: c.n
		});
		return T`<section
      class="card seteff"
      aria-label=${this.tr("sets.eff_title")}
    >
      <h2>
        ${this.tr(r.length ? "sets.eff_title" : "sets.eff_title_planner")}
      </h2>
      ${r.length ? T`<span class="muted">${this.tr("sets.eff_note")}</span>` : O}
      <div class="effrows">
        ${r.map((e) => T`<div class="effrow">
              <span>${a(e)}</span>
              <span>
                ${e.efficiency_meter == null ? T`<span class="muted"
                        >${this.tr("sets.eff_no_meter_pre")} ·
                        ${s(e)}</span
                      >` : T`${this.tr("sets.eff_meter", { meter: i(e.efficiency_meter) })}
                      · ${s(e)}
                      ${e.standby_w == null ? O : T`<span class="pill"
                              >${this.tr("sets.eff_standby", { w: Math.round(e.standby_w) })}</span
                            >`}`}
              </span>
              ${this.renderPowerReason(e)}
            </div>`)}
        ${r.length > 1 ? T`<div class="effrow total">
                <b>${this.tr("sets.eff_together")}</b>
                <b
                  >${this.tr("sets.eff_together_meter", {
			meter: i(o.efficiency_meter),
			n: o.meter_sets ?? 0
		})}
                  · ${l}</b
                >
              </div>` : O}
        ${n}
      </div>
    </section>`;
	}
	renderPowerReason(e) {
		let t = Rn(e);
		if (!t) return O;
		let n = e.power_entity;
		return T`<span class="muted small effwhy">
      ${this.tr(`sets.${t}`)}
      ${t === "eff_power_off" && n ? T`<button
              type="button"
              class="linkbtn"
              @click=${() => this.dispatchEvent(new CustomEvent("hass-more-info", {
			detail: { entityId: n },
			bubbles: !0,
			composed: !0
		}))}
            >
              ${this.tr("sets.eff_power_open")}
            </button>` : O}
    </span>`;
	}
	plannerEtaRow() {
		let e = this.view?.sets.find((e) => e.planner_efficiency)?.planner_efficiency;
		if (!e) return O;
		let t = ln(e), n = e.drain_w != null && Math.round(e.drain_w) > 0 ? this.tr("sets.planner_eta_drain", { w: Math.round(e.drain_w) }) : "", i = e.planner_basis, a = e.source === "meter" ? e.meter_basis : null, o = (e) => r(this.locale, {
			day: "numeric",
			month: "short"
		}).format(new Date(e)), s = i?.window_from && i.window_to ? ` ${this.tr("sets.planner_eta_window_all", {
			from: o(i.window_from),
			to: o(i.window_to)
		})}` : a?.window_from && a.window_to ? ` ${this.tr("sets.planner_eta_window", {
			from: o(a.window_from),
			to: o(a.window_to)
		})}${a.window_since ? ` ${this.tr("sets.planner_eta_since", { since: o(a.window_since) })}` : ""}` : "", c = (cn(e).map((e) => this.tr(`sets.${e.key}`, {
			n: e.n ?? 0,
			kwh: e.kwh == null ? "" : this.num(e.kwh, 0)
		})).join("") + n).replace(/^[,;]\s*/, "");
		return T`<div
      class="effrow planner"
      title=${this.tr(i ? `sets.planner_eta_title_${i.source}` : a ? "sets.planner_eta_title_meter" : "sets.planner_eta_title") + s}
    >
      <span>${this.tr("sets.planner_eta_label")}</span>
      <span class="pval">
        ${this.tr("sets.planner_eta_value", {
			in: t.in,
			out: t.out,
			rte: t.rte
		})}
        ${c ? T`<span class="muted small">${c}</span>` : O}
      </span>
    </div>`;
	}
	renderDays(e) {
		let t = zn(e.days, 80), n = (e) => this.num(e, 1), r = e.days[e.days.length - 1]?.date, i = e.week, a = e.days[0]?.date, o = (e) => p(`${e}T12:00:00Z`, this.locale, this.timeZone), c = (e) => {
			if (!e.quarters || e.soc_min === null || e.soc_max === null) return T`<span class="socr empty">–</span>`;
			let t = Math.max(0, Math.min(100, e.soc_min)), n = Math.max(t, Math.min(100, e.soc_max));
			return T`<span
        class="socr"
        title="${this.tr("sets.days_soc")} ${this.num(t)}–${d(n, this.locale)}"
      >
        <span class="track"
          ><span
            class="fill"
            style="left:${t}%;width:${Math.max(n - t, 1.5)}%"
          ></span
        ></span>
        <small
          >${t === n ? d(n, this.locale) : `${this.num(t)}–${d(n, this.locale)}`}</small
        >
      </span>`;
		}, l = [
			[
				this.tr("sets.days_charged"),
				`${n(i.charged)} kWh`,
				this.tr("sets.days_tile_charged", {
					solar: n(i.solar_battery),
					grid: n(i.grid_battery)
				})
			],
			[
				this.tr("sets.days_delivered"),
				`${n(i.delivered)} kWh`,
				null
			],
			...i.cycles === null ? [] : [[
				this.tr("sets.days_cycles"),
				this.num(i.cycles, 1),
				null
			]],
			...i.efficiency === null && i.efficiency_meter == null ? [] : [[
				this.tr("sets.days_tile_eff"),
				d((i.efficiency_meter ?? i.efficiency) * 100, this.locale),
				i.efficiency_meter == null ? i.efficiency_days && i.efficiency_days < 7 ? this.tr("sets.days_n", { n: i.efficiency_days }) : null : this.tr("sets.days_tile_eff_meter")
			]],
			...i.grid_price === null ? [] : [[
				this.tr("sets.days_tile_price"),
				s(i.grid_price, this.locale),
				this.tr("sets.days_tile_price_sub")
			]]
		];
		return T`<section class="card" aria-label=${this.tr("sets.days_title")}>
      <div class="head">
        <h2>${this.tr("sets.days_title")}</h2>
        <div class="legend">
          <span
            ><i style="background:var(--z-solar)"></i
            >${this.tr("sets.days_solar")}</span
          >
          <span
            ><i style="background:var(--z-charge)"></i
            >${this.tr("sets.days_grid")}</span
          >
          <span
            ><i style="background:var(--z-deliver)"></i
            >${this.tr("sets.days_house")}</span
          >
          <span
            ><i style="background:var(--z-export)"></i
            >${this.tr("sets.days_export")}</span
          >
        </div>
      </div>
      <span class="muted">${this.tr("sets.days_note")}</span>
      <div class="table bd" role="table">
        <div class="tr" role="row">
          <span role="columnheader"></span>
          ${e.days.map((e) => T`<span
                role="columnheader"
                class="dh ${e.date === r ? "today" : ""}"
                >${o(e.date)}${e.cycles ? T`<small
                        >${this.tr("sets.days_cycles_n", { n: this.num(e.cycles, 2) })}</small
                      >` : O}</span
              >`)}
        </div>
        <div class="tr bars" role="row">
          <span class="rh axis" aria-hidden="true"
            ><small>${this.tr("sets.days_up")}</small
            ><small>${this.tr("sets.days_down")}</small></span
          >
          ${t.map((t, r) => {
			let i = e.days[r], a = i.solar_battery + i.grid_battery, s = i.battery_house + i.battery_grid, c = !i.quarters || a < .05 && s < .05;
			return T`<div
              role="cell"
              class="daybar"
              style="--half:${80}px"
              aria-label="${o(i.date)}: ${this.tr("sets.days_charged")} ${n(a)} kWh, ${this.tr("sets.days_delivered")} ${n(s)} kWh"
            >
              ${c ? T`<span class="idle"
                      >${i.quarters ? this.tr("sets.days_idle") : "–"}</span
                    >` : T`<div class="up">
                        <i
                          style="height:${t.solar}px;background:var(--z-solar)"
                        ></i
                        ><i
                          style="height:${t.grid}px;background:var(--z-charge)"
                        ></i>
                        ${a >= .05 ? T`<b class="lbl">+${n(a)}</b>` : O}
                      </div>
                      <div class="dn">
                        <i
                          style="height:${t.house}px;background:var(--z-deliver)"
                        ></i
                        ><i
                          style="height:${t.export}px;background:var(--z-export)"
                        ></i>
                        ${s >= .05 ? T`<b class="lbl">−${n(s)}</b>` : O}
                      </div>`}
            </div>`;
		})}
        </div>
        <div class="tr" role="row">
          <span role="rowheader" class="rh"
            >${this.tr("sets.days_soc")}<small
              >${this.tr("sets.days_soc_sub")}</small
            ></span
          >
          ${e.days.map((e) => T`<span role="cell">${c(e)}</span>`)}
        </div>
      </div>
      <div class="tiles">
        <span class="rh"
          >${this.tr("sets.days_week")}<small
            >${a && r ? `${o(a)} – ${o(r)}` : ""}</small
          ></span
        >
        ${l.map(([e, t, n]) => T`<div class="tile">
              <small>${e}</small
              ><b>${t}</b>${n ? T`<small>${n}</small>` : O}
            </div>`)}
      </div>
      <p class="text small">
        ${this.tr(e.week.efficiency_meter == null ? "sets.days_explain" : "sets.days_explain_meter", { usable: e.usable_kwh === null ? "–" : n(e.usable_kwh) })}
      </p>
    </section>`;
	}
	renderActivity(e) {
		let t = new Date(e.now).getTime(), n = t - 864e5, r = (e) => Math.max(0, Math.min(100, (new Date(e).getTime() - n) / (t - n) * 100)), i = {
			charge: 0,
			deliver: 0
		};
		return T`<section
      class="card"
      aria-label=${this.tr("sets.activity_title")}
    >
      <div class="head">
        <h2>${this.tr("sets.activity_title")}</h2>
        <div class="legend">
          <span
            ><i style="background:${B("charge")}"></i
            >${this.tr("action.charge")}</span
          >
          <span
            ><i style="background:${B("deliver")}"></i
            >${this.tr("action.deliver")}</span
          >
          <span
            ><i style="background:${B("hold")}"></i
            >${this.tr("action.hold")}</span
          >
        </div>
      </div>
      <div class="activity" aria-hidden="true">
        ${e.activity_24h.map((e) => {
			e.action in i && (i[e.action] += 1);
			let t = r(e.start);
			return T`<div
            title="${f(e.start, this.locale, this.timeZone)}–${f(e.end, this.locale, this.timeZone)} · ${this.tr(`action.${e.action}`)}"
            style="left:${t}%;width:${r(e.end) - t}%;background:${B(e.action)}"
          ></div>`;
		})}
      </div>
      <div class="hours">
        ${[
			0,
			4,
			8,
			12,
			16,
			20
		].map((e) => T`<span>${f(new Date(n + e * 36e5).toISOString(), this.locale, this.timeZone)}</span>`)}
        <span>${this.tr("plan.now_short")}</span>
      </div>
      ${e.activity_24h.length ? O : T`<p class="text small">${this.tr("sets.no_activity")}</p>`}
    </section>`;
	}
	static {
		this.styles = b`
    .raiseline {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 4px 10px;
      margin: 4px 0;
    }
    .raiseline zephyr-raise-limit {
      flex: none;
    }
    .ceiling {
      font-size: 0.85rem;
      margin-top: 4px;
    }
    .breaker.limiting {
      border-color: rgba(224, 166, 74, 0.5);
      color: #ecc27e;
    }
    .seteff .effrows {
      margin-top: 8px;
    }
    .seteff .effrow {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 4px 12px;
      padding: 7px 0;
      border-top: 1px solid var(--divider-color, #2b312e);
    }
    .seteff .few {
      color: var(--z-muted);
    }
    .seteff .effrow.planner {
      border-top-width: 2px;
      margin-top: 6px;
    }
    .seteff .pval {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      text-align: right;
    }
    .seteff .effwhy {
      flex-basis: 100%;
      font-size: 0.8rem;
    }
    .seteff .effwhy .linkbtn {
      background: none;
      border: 0;
      padding: 0;
      margin-left: 4px;
      font: inherit;
      color: var(--z-accent, #4a8cff);
      text-decoration: underline;
      cursor: pointer;
    }
    .seteff .pill {
      margin-left: 6px;
      font-size: 0.75rem;
      padding: 1px 8px;
      border-radius: 999px;
      background: rgba(95, 192, 139, 0.15);
      color: #5fc08b;
    }
    :host {
      display: flex;
      flex-direction: column;
      gap: 20px;
      color: var(--z-text);
      font-family: var(--z-font);
    }
    .card {
      background: var(--z-card);
      border: 1px solid var(--z-border);
      border-radius: 16px;
      padding: 20px 24px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      min-width: 0;
    }
    .skeleton {
      min-height: 300px;
    }
    h2 {
      margin: 0;
      font-family: var(--z-font-head);
      font-size: 20px;
    }
    .head {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      justify-content: space-between;
      gap: 8px 12px;
    }
    .muted {
      font-size: 13px;
      color: var(--z-muted);
    }
    .text {
      margin: 0;
      font-size: 14px;
      line-height: 1.5;
      color: var(--z-muted);
    }
    .text.small {
      font-size: 13px;
    }
    .summary {
      flex-direction: row;
      flex-wrap: wrap;
      align-items: center;
      gap: 16px 32px;
    }
    .stat {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .cap {
      font-size: 12px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--z-muted);
    }
    .value {
      font-family: var(--z-font-head);
      font-size: 24px;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
    }
    .nm {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .pen {
      display: inline-grid;
      place-items: center;
      width: 28px;
      height: 28px;
      padding: 0;
      border: 1px solid var(--z-border);
      border-radius: 8px;
      background: none;
      color: var(--z-muted);
      font: inherit;
      font-size: 14px;
      cursor: pointer;
    }
    .idl {
      display: inline-flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 4px;
    }
    .ph {
      display: inline-block;
      padding: 1px 8px;
      border-radius: 999px;
      font-size: 11.5px;
      font-weight: 600;
    }
    .ph.L1 {
      background: color-mix(in srgb, #f2a900 22%, transparent);
      color: var(--z-text);
    }
    .ph.L2 {
      background: color-mix(in srgb, #3d7be6 26%, transparent);
      color: var(--z-text);
    }
    .ph.L3 {
      background: color-mix(in srgb, #16917a 28%, transparent);
      color: var(--z-text);
    }
    .ph.unk {
      background: var(--z-track);
      color: var(--z-muted);
    }
    .pg {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .card.phases {
      flex-direction: row;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px 16px;
      padding: 12px 16px;
      font-size: 13px;
    }
    .total .fuse {
      flex-basis: 100%;
      color: var(--z-warn-text);
      font-size: 12.5px;
    }
    .limits {
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-size: 13.5px;
    }
    .lim {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }
    .lim .muted {
      font-size: 12px;
    }
    .lim.zero {
      color: var(--z-warn-text);
    }
    .warnl {
      display: block;
      margin-top: 4px;
      padding: 4px 10px;
      border-radius: 8px;
      background: var(--z-warn-bg, #fdf0dc);
      color: var(--z-warn-text, #7a4a06);
      font-size: 12.5px;
    }
    .limits .more {
      margin: 0;
      padding: 8px 12px;
      border-radius: 10px;
      background: var(--z-info-bg);
      font-size: 12.5px;
    }
    .small {
      font-size: 12px;
    }
    .info {
      width: 20px;
      height: 20px;
      border-radius: 50%;
      border: 1px solid var(--z-accent, #4a8cff);
      background: none;
      color: var(--z-accent, #4a8cff);
      font: italic 600 11px/1 serif;
      cursor: pointer;
      padding: 0;
    }
    .info.on {
      background: var(--z-accent, #4a8cff);
      color: #fff;
    }
    .phases .warn {
      flex-basis: 100%;
      color: var(--z-warn-text);
      font-size: 12.5px;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(min(100%, 380px), 1fr));
      gap: 12px;
    }
    .card.compact {
      gap: 0;
      padding: 12px 16px;
      cursor: pointer;
    }
    .compact h3 {
      margin: 0;
      font-family: var(--z-font-head);
      font-size: 17px;
    }
    .compact.open {
      border-color: var(--z-charge);
    }
    .compact.off {
      opacity: 0.55;
    }
    .crow {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      gap: 4px 14px;
      margin-top: 8px;
    }
    .asked {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 13px;
      color: var(--z-muted);
    }
    dd .asked {
      font-size: inherit;
      color: var(--z-text);
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--z-track);
      border: 1px solid var(--z-muted);
      box-sizing: border-box;
    }
    .dot.on {
      background: var(--z-soc-good, #5fb37f);
      border-color: transparent;
    }
    .cstart {
      margin: 6px 0 0;
      font-size: 12px;
    }
    .distnote {
      margin: 8px 0 0;
      font-size: 13px;
      color: var(--z-temp-warm, #e8954a);
    }
    .csoc {
      font-family: var(--z-font-head);
      font-size: 24px;
      font-weight: 700;
    }
    .cmeta {
      margin-left: auto;
    }
    .bar.thin {
      height: 6px;
      margin-top: 8px;
    }
    .row {
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
      align-items: stretch;
    }
    .set {
      flex: 1 1 340px;
      max-width: 460px;
    }
    .packs {
      flex: 999 1 520px;
    }
    .chip {
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 600;
      white-space: nowrap;
      background: var(--z-track);
    }
    .chip.charging {
      background: var(--z-charge);
      color: #fff;
    }
    .chip.discharging {
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .chip.offline,
    .heads {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
      justify-content: flex-end;
    }
    .pref {
      font-size: 11.5px;
      padding: 2px 8px;
      border-radius: 999px;
      border: 1px solid var(--z-border);
      color: var(--z-muted);
      white-space: nowrap;
    }
    .pref.on {
      border-color: var(--z-accent, var(--z-charge));
      color: var(--z-accent, var(--z-charge));
      font-weight: 600;
    }
    .chip.calibrating {
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .cal {
      margin: 12px 0 4px;
      padding: 10px 12px;
      border-radius: 10px;
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .cal .muted {
      color: inherit;
      opacity: 0.85;
    }
    .cal-title {
      font-weight: 600;
    }
    .cal-bar {
      height: 6px;
      border-radius: 3px;
      background: color-mix(in srgb, var(--z-warn-text) 22%, transparent);
      margin: 8px 0 4px;
      overflow: hidden;
    }
    .cal-bar > div {
      height: 100%;
      background: var(--z-warn-text);
    }
    .cal-ends {
      display: flex;
      justify-content: space-between;
      font-size: 11.5px;
    }
    .cal p {
      margin: 6px 0 0;
      font-size: 12.5px;
    }
    p.cal.small {
      margin: 6px 0 0;
      padding: 4px 8px;
      font-size: 12px;
    }
    .calpacks {
      margin: 0 0 10px;
      font-size: 12.5px;
    }
    .chip.fault {
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .big-row {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      gap: 4px 10px;
    }
    .big {
      font-family: var(--z-font-head);
      font-size: 34px;
      font-weight: 700;
    }
    .mid {
      font-family: var(--z-font-head);
      font-size: 26px;
      font-weight: 700;
    }
    .bar {
      position: relative;
      height: 12px;
      background: var(--z-track);
      border-radius: 6px;
      overflow: hidden;
    }
    .bar.thin {
      height: 8px;
    }
    :host {
      --z-soc-low: #e06c6c;
      --z-soc-mid: #e3c45a;
      --z-soc-good: #5fb37f;
      --z-temp-cold: #5aa9e6;
      --z-temp-warm: #e8954a;
    }
    .fill {
      height: 100%;
      background: var(--z-text);
      border-radius: 6px;
    }
    .t-low,
    .t-hot {
      color: var(--z-soc-low);
    }
    .t-mid {
      color: var(--z-soc-mid);
    }
    .t-good,
    .t-normal {
      color: var(--z-soc-good);
    }
    .t-cold {
      color: var(--z-temp-cold);
    }
    .t-warm {
      color: var(--z-temp-warm);
    }
    .mark {
      position: absolute;
      top: 0;
      bottom: 0;
      border-left: 2px solid var(--z-card);
    }
    dl {
      margin: 0;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px 16px;
    }
    dt {
      font-size: 12px;
      color: var(--z-muted);
    }
    dd {
      margin: 0;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
    }
    .og {
      margin-top: 14px;
      padding-top: 12px;
      border-top: 1px solid var(--z-border);
    }
    .og-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .og-title {
      font-weight: 600;
    }
    .og-sub {
      font-size: 13px;
    }
    .og-note {
      margin: 8px 0 0;
      font-size: 13px;
    }
    .og-warn {
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .seg {
      display: inline-flex;
      padding: 3px;
      border-radius: 999px;
      background: var(--z-track);
    }
    .seg button {
      min-height: 30px;
      padding: 0 14px;
      border: 0;
      border-radius: 999px;
      background: none;
      color: var(--z-text);
      font: inherit;
      cursor: pointer;
    }
    .seg button.on {
      background: var(--z-text);
      color: var(--z-on-text);
      font-weight: 600;
    }
    .seg button:disabled {
      cursor: default;
      opacity: 0.6;
    }
    .sf {
      margin-top: 14px;
      padding: 10px 12px;
      border-radius: 10px;
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
      font-size: 13px;
      display: grid;
      gap: 3px;
    }
    .sf .muted {
      color: inherit;
      opacity: 0.8;
    }
    .sf-title {
      font-weight: 600;
      font-size: 14px;
    }
    .sf-past {
      margin: 12px 0 0;
      font-size: 13px;
    }
    .foot {
      margin-top: auto;
      padding-top: 12px;
      border-top: 1px solid var(--z-border);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-size: 13px;
      color: var(--z-muted);
    }
    .button {
      min-height: 44px;
      display: inline-flex;
      align-items: center;
      padding: 0 16px;
      border-radius: 999px;
      border: 1px solid var(--z-border);
      text-decoration: none;
      font-size: 14px;
      color: var(--z-text);
    }
    .button:focus-visible {
      outline: 2px solid var(--z-charge);
      outline-offset: 2px;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
      gap: 12px;
    }
    .pack {
      border: 1px solid var(--z-border);
      border-radius: 12px;
      padding: 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .pack.off {
      opacity: 0.6;
    }
    .ph {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 8px;
    }
    .pack dl {
      font-size: 14px;
      gap: 8px 12px;
    }
    .delta {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }
    .tag {
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 600;
    }
    .tag.good,
    .cell.good {
      background: var(--z-good-bg);
      color: var(--z-good-text);
    }
    .tag.balancing,
    .cell.balancing {
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
    }
    .tag.imbalance,
    .cell.imbalance {
      background: var(--z-bad-bg);
      color: var(--z-bad-text);
    }
    .tag.none {
      background: var(--z-track);
      color: var(--z-muted);
    }
    .table {
      display: flex;
      flex-direction: column;
      gap: 6px;
      overflow-x: auto;
    }
    .tr {
      display: grid;
      grid-template-columns: 130px repeat(7, minmax(52px, 1fr));
      gap: 6px;
      align-items: center;
    }
    .dh {
      text-align: center;
      font-size: 12px;
      color: var(--z-muted);
    }
    .rh {
      font-size: 14px;
      font-weight: 600;
    }
    .cell {
      min-height: 36px;
      display: flex;
      align-items: center;
      justify-content: center;
      border-radius: 8px;
      font-size: 13px;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
    }
    .cell.val {
      background: var(--z-track);
      font-weight: 400;
      font-size: 14px;
    }
    .cell.val.empty {
      color: var(--z-muted);
    }
    .cell.val {
      white-space: nowrap;
    }
    .dh.today {
      color: var(--z-text);
      font-weight: 600;
    }
    .rh small {
      display: block;
      font-size: 12px;
      font-weight: 400;
      color: var(--z-muted);
    }
    .rh.axis {
      align-self: stretch;
      display: flex;
      flex-direction: column;
      justify-content: space-around;
    }
    .daybar {
      position: relative;
      height: calc(var(--half) * 2 + 8px);
      border-top: 0;
      background: linear-gradient(var(--z-border), var(--z-border)) 0
        calc(var(--half) + 4px) / 100% 1px no-repeat;
    }
    .daybar .up,
    .daybar .dn {
      position: absolute;
      left: 25%;
      right: 25%;
      display: flex;
    }
    .daybar .up {
      bottom: calc(var(--half) + 4px);
      flex-direction: column-reverse;
    }
    .daybar .dn {
      top: calc(var(--half) + 5px);
      flex-direction: column;
    }
    .daybar i {
      display: block;
    }
    .daybar .up i:last-child {
      border-radius: 4px 4px 0 0;
    }
    .daybar .dn i:last-child {
      border-radius: 0 0 4px 4px;
    }
    .sr {
      position: absolute;
      width: 1px;
      height: 1px;
      overflow: hidden;
      clip: rect(0 0 0 0);
    }
    .dh small {
      display: block;
      font-size: 11px;
      font-weight: 400;
      color: var(--z-muted);
    }
    .bd .daybar {
      margin: 20px 0;
    }
    .daybar .lbl {
      font-size: 12px;
      font-weight: 600;
      font-variant-numeric: tabular-nums;
      text-align: center;
      white-space: nowrap;
      margin: 2px -20px;
    }
    .daybar .idle {
      position: absolute;
      left: 0;
      right: 0;
      top: calc(var(--half) - 6px);
      text-align: center;
      font-size: 12px;
      color: var(--z-muted);
      background: var(--z-card);
    }
    .socr {
      display: flex;
      flex-direction: column;
      align-items: stretch;
      gap: 3px;
      padding: 0 6px;
      text-align: center;
    }
    .socr.empty {
      color: var(--z-muted);
    }
    .socr .track {
      position: relative;
      height: 8px;
      border-radius: 4px;
      background: var(--z-track);
    }
    .socr .fill {
      position: absolute;
      top: 0;
      bottom: 0;
      border-radius: 4px;
      background: color-mix(in srgb, var(--z-text) 55%, transparent);
    }
    .socr small {
      font-size: 12px;
      color: var(--z-muted);
      font-variant-numeric: tabular-nums;
    }
    .tiles {
      display: grid;
      grid-template-columns: 130px repeat(auto-fit, minmax(110px, 1fr));
      gap: 8px;
      align-items: stretch;
      border-top: 1px solid var(--z-border);
      padding-top: 12px;
      margin-top: 4px;
    }
    .tiles .rh {
      align-self: center;
    }
    .tile {
      display: flex;
      flex-direction: column;
      gap: 2px;
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--z-track);
    }
    .tile b {
      font-size: 17px;
      font-variant-numeric: tabular-nums;
    }
    .tile small {
      font-size: 12px;
      color: var(--z-muted);
    }
    .week {
      display: grid;
      grid-template-columns: 130px 1fr;
      gap: 6px;
      align-items: center;
      border-top: 1px solid var(--z-border);
      padding-top: 12px;
      font-size: 14px;
    }
    @media (max-width: 600px) {
      .tr {
        grid-template-columns: 84px repeat(7, minmax(64px, 1fr));
      }
      .week,
      .tiles {
        grid-template-columns: 1fr 1fr;
      }
    }
    .legend {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      font-size: 13px;
      color: var(--z-muted);
    }
    .legend span {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .legend i {
      width: 14px;
      height: 14px;
      border-radius: 3px;
      display: inline-block;
    }
    .activity {
      position: relative;
      height: 22px;
      border-radius: 6px;
      overflow: hidden;
      background: var(--z-track);
    }
    .activity div {
      position: absolute;
      top: 0;
      bottom: 0;
    }
    .hours {
      display: flex;
      justify-content: space-between;
      font-size: 11px;
      color: var(--z-muted);
      font-variant-numeric: tabular-nums;
    }
    @media (max-width: 700px) {
      .card {
        padding: 16px;
      }
      .set {
        max-width: none;
      }
    }
  `;
	}
};
V([M({ attribute: !1 })], K.prototype, "days", void 0), V([M({ attribute: !1 })], K.prototype, "view", void 0), V([M({ attribute: !1 })], K.prototype, "fuseGroups", void 0), V([M({ attribute: !1 })], K.prototype, "sharedBreaker", void 0), V([M({ attribute: !1 })], K.prototype, "uiLang", void 0), V([M()], K.prototype, "locale", void 0), V([M()], K.prototype, "timeZone", void 0), V([M({ type: Boolean })], K.prototype, "admin", void 0), V([M({ attribute: !1 })], K.prototype, "general", void 0), V([M({ attribute: !1 })], K.prototype, "save", void 0), V([M({ attribute: !1 })], K.prototype, "setOffgrid", void 0), V([M({ attribute: !1 })], K.prototype, "raiseCharge", void 0), V([M({ type: Boolean })], K.prototype, "shadow", void 0), V([M({ attribute: !1 })], K.prototype, "states", void 0), V([M({ attribute: !1 })], K.prototype, "reload", void 0), V([N()], K.prototype, "openSet", void 0), V([N()], K.prototype, "ogError", void 0), V([N()], K.prototype, "limitTip", void 0), V([N()], K.prototype, "editing", void 0), K = V([h("zephyr-sets")], K);
// src/airco.ts
function Kn(e, t) {
	let n = e ?? "airco";
	return n === "other" ? P(t, "aircos.kind_text_other") : P(t, `aircos.kinds.${n}`);
}
function qn(e, t, n) {
	let r = (e[t]?.name ?? "").trim();
	if (r) return r;
	let i = e[t]?.kind ?? "airco", a = e.map((e, t) => ({
		k: e.kind ?? "airco",
		j: t
	})).filter((e) => e.k === i), o = Kn(i, n);
	return a.length > 1 ? `${o} ${a.findIndex((e) => e.j === t) + 1}` : o;
}
function Jn(e, t) {
	let n = new Set(e.map((e) => e.kind ?? "airco")), [r] = [...n];
	return n.size === 1 && r !== "other" ? P(t, `aircos.kinds_head.${r}`) : P(t, "aircos.n_consumers", { n: Math.max(e.length, 2) });
}
var Yn = 10;
function Xn(e, t) {
	if (!e) return !1;
	let n = e.items?.find((e) => e.id === t);
	return n ? (n.running ?? n.active) && n.power_w < Yn && (n.power_source ?? "counter") === "counter" : !e.items?.length && t === "airco" && e.active && e.power_w < Yn;
}
var Zn = /* @__PURE__ */ new Set(["idle", "off"]);
function Qn(e, t) {
	return c(e, t);
}
function $n(e, t, n) {
	if (!e) return null;
	let r = e.items ?? [], a = r.length > 1, o = (e) => e.running ?? e.active, s = r.filter(o), c = s.length === 1 ? s[0] : r.length === 1 ? r[0] : null, l = c ? qn(r, r.indexOf(c), t) : Kn("airco", t), u = (c?.kind ?? (r.length ? null : "airco")) === "airco" ? e.mode === "heat" ? "heat" : e.mode === "cool" ? "cool" : null : null;
	if (e.running ?? e.active) {
		let d = a && s.length !== 1, f = e.power_w > 0 ? d ? P(t, "airco.blocked_many", {
			who: Jn(s.length ? s : r, t),
			kw: Qn(e.power_w, n)
		}) : P(t, "airco.blocked", {
			name: l,
			kw: Qn(e.power_w, n)
		}) : d ? P(t, "airco.blocked_many_unknown", { who: Jn(s.length ? s : r, t) }) : P(t, "airco.blocked_on", { name: l });
		e.excluded_w > 0 && e.excluded_w < e.power_w - 50 && (f += ` ${P(t, "airco.kept_off", { kw: Qn(e.excluded_w, n) })}`);
		let p = e.quality === "fading" || e.quality === "starting" ? P(t, "airco.estimate_more", { kwh: i(n, { maximumFractionDigits: 2 }).format(e.last_step_kwh || .25) }) : null, m = d ? r.map((e, t) => ({
			a: e,
			i: t
		})).filter(({ a: e }) => o(e)).map(({ a: i, i: a }) => `${qn(r, a, t)} ${Xn(e, i.id) ? P(t, "airco.on_pending") : Qn(i.power_w, n)}`).join(" · ") : null, h = (c?.power_source ?? "counter") !== "counter", g = !a && e.power_w <= 0 && !h;
		return {
			text: f,
			allowed: !1,
			estimate: g ? null : p,
			icon: u,
			detail: m,
			pending: g
		};
	}
	return e.has_climate && e.mode && e.mode !== "off" && e.action && !Zn.has(e.action) ? {
		text: P(t, "airco.allowed", { mode: P(t, `settings.options.${e.mode}`).toLowerCase() }),
		allowed: !0,
		estimate: null,
		icon: u
	} : null;
}
function er(e, t, n = !1) {
	let r = new Set((e ?? []).map((e) => e.kind ?? "airco")), [i] = [...r];
	if (r.size === 1 && i !== "other") {
		let e = Kn(i, t);
		return n || i === "quooker" ? e : e.charAt(0).toLowerCase() + e.slice(1);
	}
	return P(t, n ? "aircos.large_cap" : "aircos.large");
}
// src/flow.ts
function tr(e, t, n, r = 0, i = 0) {
	let a = Math.max(0, e ?? 0), o = t ?? 0, s = n ?? 0, c = Math.max(0, o + a - s), l = Math.max(0, s), u = Math.max(0, -s), d = Math.min(Math.max(0, i ?? 0), l, a), f = Math.min(a - d, c), p = d + Math.min(a - d - f, l - d), m = Math.max(0, a - f - p), h = Math.min(u, c - f), g = Math.max(0, u - h), _ = Math.max(0, c - f - h), v = Math.max(0, l - p);
	return {
		solar: a,
		grid: o,
		battery: s,
		house: c,
		airco: Math.min(Math.max(0, r), c),
		paths: {
			solar_house: f,
			solar_battery: p,
			solar_grid: m,
			grid_house: _,
			grid_battery: v,
			battery_house: h,
			battery_grid: g
		}
	};
}
var q = {
	solar: [320, 92],
	grid: [104, 250],
	house: [536, 250],
	battery: [320, 408]
}, J = [320, 250], nr = 50;
function rr(e, t) {
	let [n, r] = q[e], [i, a] = q[t], o = (e, t, n, r) => {
		let i = Math.hypot(n - e, r - t) || 1;
		return [e + (n - e) / i * 56, t + (r - t) / i * 56];
	}, [s, c] = o(n, r, J[0], J[1]), [l, u] = o(i, a, J[0], J[1]);
	return `M${s.toFixed(1)},${c.toFixed(1)} Q${J[0]},${J[1]} ${l.toFixed(1)},${u.toFixed(1)}`;
}
var ir = {
	solar: "M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zm0-5v2.5m0 15V22M2 12h2.5m15 0H22M4.9 4.9l1.8 1.8m10.6 10.6 1.8 1.8M4.9 19.1l1.8-1.8m10.6-10.6 1.8-1.8",
	grid: "M9 2 6 22m9-20 3 20M5.5 8h13M4.5 14h15M12 2v20",
	house: "M3.5 11.5 12 4.5l8.5 7M6 10v9.5h12V10M10 19.5v-5h4v5",
	battery: "M8 5.5h8a1.5 1.5 0 0 1 1.5 1.5v12.5A1.5 1.5 0 0 1 16 21H8a1.5 1.5 0 0 1-1.5-1.5V7A1.5 1.5 0 0 1 8 5.5zM10 3h4"
}, Y = class extends j {
	constructor(...e) {
		super(...e), this.uiLang = "en", this.locale = "en", this.narrow = !1, this.onMedia = () => this.narrow = !!this.media?.matches;
	}
	connectedCallback() {
		super.connectedCallback(), this.media = window.matchMedia("(max-width: 600px)"), this.media.addEventListener("change", this.onMedia), this.onMedia();
	}
	disconnectedCallback() {
		this.media?.removeEventListener("change", this.onMedia), super.disconnectedCallback();
	}
	tr(e, t = {}) {
		return P(this.uiLang, e, t);
	}
	render() {
		let e = this.now;
		if (!e) return T`<div class="skeleton"></div>`;
		let t = e.excluded?.active ? e.excluded.power_w ?? 0 : 0, n = tr(e.solar_w, e.grid_w, e.battery_w, t, e.solar_sets_w), r = n.paths, i = Math.max(500, ...Object.values(r)), a = (e, t, n, a) => {
			let o = r[e], s = rr(t, n);
			if (o < 10) return E`<path d=${s} class="track"></path>`;
			let c = Math.min(1, o / i), l = 2 + Math.round(c * 3), u = (3.2 - c * 1.8).toFixed(2);
			return E`<path d=${s} class="track lit ${a}" style=${`stroke-width:${2 + c * 3}`}></path>
        ${Array.from({ length: l }, (e, t) => E`<circle r=${3 + c * 2.5} class=${`dot ${a}`}>
          <animateMotion dur=${`${u}s`} repeatCount="indefinite" begin=${`-${(t * Number(u) / l).toFixed(2)}s`} path=${s}></animateMotion>
        </circle>`)}`;
		}, o = e.soc, s = 2 * Math.PI * 46;
		return T`<section class="card" aria-labelledby="fl-title">
      <div class="head">
        <h2 id="fl-title">${this.tr("flow.title")}</h2>
        ${e.live ? O : T`<span class="chip">${this.tr("flow.shadow_chip")}</span>`}
      </div>
      <svg
        viewBox=${this.narrow ? "0 0 640 620" : "0 0 640 540"}
        class=${this.narrow ? "stage narrow" : "stage"}
        role="img"
        aria-label=${this.summary(n)}
      >
        <defs>
          <radialGradient id="glow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" class="glow0"></stop>
            <stop offset="100%" class="glow1"></stop>
          </radialGradient>
        </defs>
        <circle cx=${J[0]} cy=${J[1]} r="150" fill="url(#glow)"></circle>
        ${a("solar_house", "solar", "house", "sun")}
        ${a("solar_battery", "solar", "battery", "sun")}
        ${a("solar_grid", "solar", "grid", "sun")}
        ${a("grid_house", "grid", "house", "grid")}
        ${a("grid_battery", "grid", "battery", "grid")}
        ${a("battery_house", "battery", "house", "bat")}
        ${a("battery_grid", "battery", "grid", "bat")}
        <circle cx=${J[0]} cy=${J[1]} r="5" class="hub"></circle>
        ${this.node("solar", this.tr("flow.solar"), c(n.solar, this.locale), e.curtail?.active && e.curtail.percent !== null ? this.tr("flow.curtailed", { pct: e.curtail.percent }) : e.curtail?.active && e.curtail.switch_on ? this.tr("flow.inverter_off") : n.solar < 10 ? this.tr("flow.none") : e.solar_estimated ? this.tr("flow.estimated") : "", n.solar >= 10)}
        ${this.node("grid", this.tr(Math.abs(n.grid) < 30 ? "flow.grid" : n.grid > 0 ? "flow.grid_in" : "flow.grid_out"), c(Math.abs(n.grid), this.locale), Math.abs(n.grid) < 30 ? this.tr("flow.balanced") : "", Math.abs(n.grid) >= 30)}
        ${this.node("house", this.tr("flow.house"), c(n.house, this.locale), n.airco >= 10 ? this.tr("flow.airco", {
			w: c(n.airco, this.locale),
			what: er(e.excluded?.items?.filter((e) => e.active), this.uiLang)
		}) : "", !0)}
        ${this.node("battery", this.tr(n.battery > 10 ? "flow.charging" : n.battery < -10 ? "flow.delivering" : "flow.battery"), c(Math.abs(n.battery), this.locale), e.curtail?.export_blocked ? `${o === null ? "" : `${d(o, this.locale)} · `}${this.tr("flow.export_blocked")}` : o === null ? "" : d(o, this.locale), Math.abs(n.battery) > 10)}
        ${o === null ? O : E`<circle cx=${q.battery[0]} cy=${q.battery[1]} r=${46} class="socring"
              stroke-dasharray=${`${s * Math.max(0, Math.min(100, o)) / 100} ${s}`}
              transform=${`rotate(-90 ${q.battery[0]} ${q.battery[1]})`}></circle>`}
      </svg>
      <p class="sum">${this.summary(n)}</p>
    </section>`;
	}
	summary(e) {
		let t = [], n = e.paths, r = (e) => c(e, this.locale);
		if (n.solar_house >= 10 && t.push(this.tr("flow.s_solar_house", { w: r(n.solar_house) })), n.battery_house >= 10 && t.push(this.tr("flow.s_battery_house", { w: r(n.battery_house) })), n.grid_house >= 10 && t.push(this.tr("flow.s_grid_house", { w: r(n.grid_house) })), n.solar_battery >= 10 && t.push(this.tr("flow.s_solar_battery", { w: r(n.solar_battery) })), n.grid_battery >= 10 && t.push(this.tr("flow.s_grid_battery", { w: r(n.grid_battery) })), n.solar_grid + n.battery_grid >= 10 && t.push(this.tr("flow.s_export", { w: r(n.solar_grid + n.battery_grid) })), !t.length) return this.tr("flow.s_idle");
		let i = t.join("; ");
		return `${i.charAt(0).toUpperCase()}${i.slice(1)}.`;
	}
	node(e, t, n, r, i) {
		let [a, o] = q[e], s = this.narrow ? 1.7 : 1, c = e === "solar" && this.narrow, l = c ? a + nr + 16 : a, u = c ? o - 30 : e === "solar" ? o - nr - 44 : o + nr + 26 * s, d = c ? "start" : "middle";
		return E`<g class=${`node ${e}${i ? " active" : ""}`} text-anchor=${d}>
      <circle cx=${a} cy=${o} r=${58} class="halo"></circle>
      <circle cx=${a} cy=${o} r=${nr} class="disc"></circle>
      <circle cx=${a} cy=${o} r=${46} class="ring"></circle>
      <g transform=${`translate(${a - 22} ${o - 22}) scale(1.833)`}><path d=${ir[e]} class="icon"></path></g>
      <text x=${l} y=${u} class="label" text-anchor=${d}>${t.toUpperCase()}</text>
      <text x=${l} y=${u + 26 * s} class="value" text-anchor=${d}>${n}</text>
      ${r ? E`<text x=${l} y=${u + 44 * s} class="sub" text-anchor=${d}>${r}</text>` : O}
    </g>`;
	}
	static {
		this.styles = b`
    :host {
      display: block;
      color: var(--z-text);
      font-family: var(--z-font);
    }
    .card {
      background: var(--z-card);
      border: 1px solid var(--z-border);
      border-radius: 20px;
      padding: 20px 24px 22px;
      display: flex;
      flex-direction: column;
      gap: 6px;
      max-width: 760px;
      margin: 0 auto;
    }
    .head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
    }
    h2 {
      margin: 0;
      font-family: var(--z-font-head);
      font-size: 20px;
    }
    .chip {
      padding: 3px 10px;
      border-radius: 999px;
      background: var(--z-info-bg);
      font-size: 12px;
      color: var(--z-muted);
    }
    .stage {
      width: 100%;
      height: auto;
      overflow: visible;
    }
    .glow0 {
      stop-color: var(--z-charge);
      stop-opacity: 0.08;
    }
    .glow1 {
      stop-color: var(--z-charge);
      stop-opacity: 0;
    }
    .track {
      fill: none;
      stroke: var(--z-border);
      stroke-width: 2;
      stroke-linecap: round;
    }
    .track.lit {
      opacity: 0.55;
    }
    .track.sun,
    .dot.sun {
      stroke: var(--z-solar);
      fill: var(--z-solar);
    }
    .track.grid,
    .dot.grid {
      stroke: var(--z-hold-b, var(--z-muted));
      fill: var(--z-hold-b, var(--z-muted));
    }
    .track.bat,
    .dot.bat {
      stroke: var(--z-deliver);
      fill: var(--z-deliver);
    }
    .track.lit {
      fill: none;
    }
    .dot {
      stroke: none !important;
      filter: drop-shadow(0 0 3px rgba(0, 0, 0, 0.15));
    }
    .hub {
      fill: var(--z-border);
    }
    .halo {
      fill: none;
      stroke: transparent;
      stroke-width: 10;
    }
    .disc {
      fill: var(--z-card);
      stroke: var(--z-border);
      stroke-width: 1.5;
    }
    .ring {
      fill: none;
      stroke: var(--z-track);
      stroke-width: 5;
    }
    .solar.active .ring {
      stroke: var(--z-solar);
    }
    .grid.active .ring {
      stroke: var(--z-hold-b, var(--z-muted));
    }
    .house .ring {
      stroke: var(--z-charge);
    }
    .battery.active .ring {
      stroke: var(--z-track);
    }
    .solar.active .halo {
      stroke: var(--z-solar);
      opacity: 0.18;
    }
    .battery.active .halo {
      stroke: var(--z-deliver);
      opacity: 0.18;
    }
    .socring {
      fill: none;
      stroke: var(--z-export);
      stroke-width: 5;
      stroke-linecap: round;
    }
    .icon {
      fill: none;
      stroke: var(--z-text);
      stroke-width: 1.4;
      stroke-linecap: round;
      stroke-linejoin: round;
    }
    text {
      fill: var(--z-text);
    }
    .label {
      font-size: 12px;
      letter-spacing: 0.08em;
      fill: var(--z-muted);
      font-weight: 600;
    }
    .value {
      font-family: var(--z-font-head);
      font-size: 24px;
      font-weight: 700;
    }
    .sub {
      font-size: 13px;
      fill: var(--z-muted);
    }
    .sum {
      margin: 0;
      font-size: 14px;
      line-height: 1.5;
      color: var(--z-muted);
      text-align: center;
    }
    .skeleton {
      height: 420px;
      border-radius: 16px;
      background: var(--z-track);
    }
    @media (prefers-reduced-motion: reduce) {
      .dot {
        display: none;
      }
      .track.lit {
        opacity: 1;
      }
    }
    @media (max-width: 600px) {
      .card {
        padding: 14px;
      }
      /* The drawing shrinks with the screen; the text in it should not. */
      .label {
        font-size: 20px;
      }
      .value {
        font-size: 36px;
      }
      .sub {
        font-size: 20px;
      }
      .head {
        flex-wrap: wrap;
      }
    }
  `;
	}
};
V([M({ attribute: !1 })], Y.prototype, "now", void 0), V([M({ attribute: !1 })], Y.prototype, "uiLang", void 0), V([M()], Y.prototype, "locale", void 0), V([N()], Y.prototype, "narrow", void 0), Y = V([h("zephyr-flow")], Y);
// src/now.ts
var ar = /* @__PURE__ */ new Set([
	"delivering",
	"charging_solar",
	"plan_charge",
	"plan_hold",
	"plan_export"
]), or = /* @__PURE__ */ new Set([
	"p1_missing",
	"p1_lost",
	"p1_stale",
	"p1_too_slow",
	"no_set",
	"blocked",
	"temperature"
]);
function sr(e) {
	return !e || ar.has(e) ? "hide" : or.has(e) ? "warn" : "note";
}
function cr(e, t) {
	let n = Math.round(e), r = n > 0 ? "+" : n < 0 ? "−" : "", i = Math.abs(n) <= 50 ? "zero" : n > 0 ? "import" : "export";
	return {
		text: `${r}${a(Math.abs(n), t, 0)} W`,
		kind: i
	};
}
var lr = [
	[
		[
			"sun",
			"house",
			"solar_house"
		],
		[
			"sun",
			"battery",
			"solar_battery"
		],
		[
			"sun",
			"grid",
			"solar_grid"
		]
	],
	[[
		"grid",
		"house",
		"grid_house"
	], [
		"grid",
		"battery",
		"grid_battery"
	]],
	[[
		"batt",
		"house",
		"battery_house"
	], [
		"batt",
		"grid",
		"battery_grid"
	]]
];
function ur(e) {
	return lr.map((t) => t.map(([t, n, r]) => ({
		key: r,
		from: t,
		to: n,
		w: Math.max(0, Math.round(e[r] ?? 0))
	})));
}
function dr(e) {
	return e.live || e.grid_w === null || e.grid_measured_w === null || e.grid_measured_w === void 0 || e.battery_w === null ? e.battery_w : e.battery_w + e.grid_w - e.grid_measured_w;
}
function fr(e) {
	return !e.live && e.grid_measured_w !== null && e.grid_measured_w !== void 0;
}
function pr(e, t, n = 0) {
	return fr(e) ? t === "measured" ? tr(e.solar_w, e.grid_measured_w ?? null, e.battery_w, n, e.solar_sets_w) : tr(e.solar_w, e.grid_w, dr(e), n, e.solar_sets_w) : tr(e.solar_w, e.grid_w, e.battery_w, n, e.solar_sets_w);
}
var mr = 50;
function hr(e) {
	let { soc: t, battery_w: n, capacity_kwh: r } = e;
	if (t === null || n === null || r === null || r <= 0 || Math.abs(n) < mr) return null;
	let i = n > 0, a = i ? e.max_soc : e.min_soc + Math.max(0, e.buffer_pct ?? 0), o = Math.abs(a - t) / 100 * r;
	return (i ? a - t : t - a) <= 0 || o <= 0 ? null : {
		kind: i ? "full" : "empty",
		minutes: Math.round(o / (Math.abs(n) / 1e3) * 60)
	};
}
var gr = class {
	constructor() {
		this.seen = /* @__PURE__ */ new Map();
	}
	widest(e, t, n = Date.now()) {
		let r = t.replace(/\d/g, "0"), i = (this.seen.get(e) ?? []).filter((e) => n - e.at < 12e4 && e.text.length > r.length);
		return i.push({
			text: r,
			at: n
		}), this.seen.set(e, i), i[0].text;
	}
}, _r = b`
  .steady {
    display: inline-grid;
    font-variant-numeric: tabular-nums;
  }
  .steady::after {
    content: attr(data-room);
    height: 0;
    overflow: hidden;
    visibility: hidden;
  }
  .steady-title {
    display: grid;
    font-variant-numeric: tabular-nums;
  }
  .steady-title > *,
  .steady-title::after {
    grid-area: 1 / 1;
    min-width: 0;
  }
  .steady-title::after {
    content: attr(data-room);
    visibility: hidden;
  }
`;
// src/cards.ts
function vr(e, t, n) {
	if (!e.length) return null;
	let i = r("en-CA", {
		timeZone: n,
		year: "numeric",
		month: "2-digit",
		day: "2-digit"
	}), a = (e) => i.format(e), o = a(t);
	return e.filter((e) => a(new Date(e.start)) === o && new Date(e.start).getTime() + 9e5 > t.getTime()).reduce((e, t) => e + Math.max(0, t.solar ?? 0) * .25, 0);
}
var yr = 6e4, br = 1e4, X = class extends j {
	constructor(...e) {
		super(...e), this.error = null, this.loadedOnce = !1, this.expanded = !1, this.applyTheme = () => {
			this.toggleAttribute("dark", Ut(this, this.hass?.themes?.darkMode));
		};
	}
	get uiLang() {
		return nt(this.hass?.locale?.language ?? this.hass?.language);
	}
	get locale() {
		return n(this.uiLang, this.hass?.locale?.language ?? this.hass?.language);
	}
	get timeZone() {
		return this.hass?.config.time_zone ?? Intl.DateTimeFormat().resolvedOptions().timeZone;
	}
	tr(e, t = {}) {
		return P(this.uiLang, e, t);
	}
	openPanel() {
		history.pushState(null, "", "/zephyr"), window.dispatchEvent(new CustomEvent("location-changed"));
	}
	tapCard(e) {
		if (e !== "none") {
			if (e === "panel") return this.openPanel();
			this.expanded = !0, this.updateComplete.then(() => {
				let e = this.renderRoot.querySelector("dialog.zx");
				e && !e.open && e.showModal(), this.onExpand();
			});
		}
	}
	async onExpand() {}
	closeExpanded() {
		this.renderRoot.querySelector("dialog.zx")?.close();
	}
	renderExpanded(e, t, n, r, i) {
		return T`<dialog
      class="zx"
      aria-label=${e}
      @close=${() => this.expanded = !1}
      @click=${(e) => {
			e.target === e.currentTarget && this.closeExpanded();
		}}
    >
      <div class="zxin">
        <div class="zxhead">
          <h2>
            ${e}${t ? T`<span class="zxsub">${t}</span>` : O}
          </h2>
          <button
            type="button"
            class="zxclose"
            aria-label=${this.tr("card.x_close")}
            @click=${() => this.closeExpanded()}
          >
            ✕
          </button>
        </div>
        ${n}
        <div class="zxfoot">
          <span class="muted">${r}</span>
          <button
            type="button"
            class="zxopen"
            @click=${() => {
			this.closeExpanded(), this.openPanel();
		}}
          >
            ${i}
          </button>
        </div>
      </div>
    </dialog>`;
	}
	stat(e, t, n, r = "") {
		return T`<div class="zxstat">
      <span class="muted">${e}</span>
      <b class=${r}>${t}</b>
      <span class="muted">${n}</span>
    </div>`;
	}
	connectedCallback() {
		super.connectedCallback(), window.addEventListener(zt, this.applyTheme), this.timer = window.setInterval(() => void this.safeLoad(), this.every), this.hass && this.safeLoad();
	}
	disconnectedCallback() {
		super.disconnectedCallback(), window.removeEventListener(zt, this.applyTheme), window.clearInterval(this.timer);
	}
	updated() {
		this.applyTheme(), this.hass && !this.loadedOnce && (this.loadedOnce = !0, this.safeLoad());
	}
	async safeLoad() {
		if (this.hass && !document.hidden) try {
			await this.load(), this.error = null;
		} catch {
			this.error = this.tr("card.not_loaded");
		}
	}
	static {
		this.styles = [Lt, b`
      :host {
        display: block;
        container-type: inline-size;
      }
      ha-card {
        display: block;
        padding: 16px 18px;
        color: var(--z-text);
        font-family: var(--z-font);
        background: var(
          --ha-card-background,
          var(--card-background-color, var(--z-card))
        );
      }
      h2 {
        margin: 0;
        font-family: var(--z-font-head);
        font-size: 18px;
      }
      .muted {
        color: var(--z-muted);
      }
      .err {
        margin: 0;
        font-size: 13px;
        color: var(--z-muted);
      }
      ha-card.tap {
        cursor: pointer;
      }
      dialog.zx {
        padding: 0;
        border: 1px solid var(--z-border);
        border-radius: 16px;
        background: var(--z-card);
        color: var(--z-text);
        font-family: var(--z-font);
        width: min(920px, calc(100vw - 24px));
        max-height: calc(100vh - 24px);
        box-shadow: 0 20px 60px rgba(0, 0, 0, 0.45);
      }
      dialog.zx::backdrop {
        background: rgba(0, 0, 0, 0.5);
      }
      .zxin {
        padding: 18px 22px;
      }
      .zxhead {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 12px;
        margin-bottom: 14px;
      }
      .zxsub {
        margin-left: 10px;
        font-family: var(--z-font);
        font-size: 13px;
        font-weight: 400;
        color: var(--z-muted);
      }
      .zxclose {
        flex: none;
        width: 36px;
        height: 36px;
        min-height: 36px;
        border-radius: 50%;
        border: 1px solid var(--z-border);
        background: transparent;
        color: var(--z-text);
        font-size: 15px;
        cursor: pointer;
      }
      .zxstats {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
        gap: 12px 16px;
      }
      .zxstat {
        display: flex;
        flex-direction: column;
        gap: 1px;
        font-size: 12px;
      }
      .zxstat b {
        font-family: var(--z-font-head);
        font-size: 22px;
        font-variant-numeric: tabular-nums;
      }
      .zxsep {
        border-top: 1px solid var(--z-border);
        margin: 14px 0 12px;
      }
      .zxh3 {
        margin: 0 0 8px;
        font-size: 13px;
        font-weight: 600;
        color: var(--z-muted);
      }
      .zxcols {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
        gap: 16px 20px;
      }
      .zxkv {
        display: grid;
        grid-template-columns: 1fr auto;
        gap: 3px 10px;
        font-size: 13px;
        font-variant-numeric: tabular-nums;
      }
      .zxkv > :nth-child(even) {
        text-align: right;
      }
      .zxfoot {
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 16px;
        font-size: 13px;
      }
      .zxopen {
        border: 0;
        border-radius: 10px;
        padding: 8px 14px;
        min-height: 36px;
        background: var(--z-text);
        color: var(--z-card);
        font: inherit;
        font-weight: 600;
        cursor: pointer;
      }
      .lo {
        color: #238b57;
      }
      .hi {
        color: #c74747;
      }
    `];
	}
};
V([M({ attribute: !1 })], X.prototype, "hass", void 0), V([N()], X.prototype, "error", void 0), V([N()], X.prototype, "expanded", void 0);
var Z = class extends X {
	constructor(...e) {
		super(...e), this.config = { type: "" }, this.bigPeriod = "both";
	}
	get every() {
		return yr;
	}
	async load() {
		this.view = await this.hass.callWS({ type: "zephyr/plan" });
	}
	onCardClick(e) {
		e.composedPath().some((e) => e instanceof HTMLButtonElement || e instanceof HTMLDialogElement) || this.tapCard(this.config.tap);
	}
	render() {
		let e = this.config, t = Math.min(480, Math.max(60, Number(e.height) || 96));
		return T`<ha-card
      class=${e.tap === "none" ? "" : "tap"}
      @click=${(e) => this.onCardClick(e)}
    >
      ${this.error && !this.view ? T`<p class="err">${this.error}</p>` : O}
      <zephyr-prices-plan
        embedded
        style=${`--z-plot-h:${t}px`}
        .view=${this.view}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        .timeZone=${this.timeZone}
        .period=${this.period ?? e.period ?? "today"}
        .opts=${{
			title: e.title,
			lane: e.lane,
			buttons: e.buttons,
			labels: e.labels,
			now_marker: e.now_marker,
			axis: e.axis,
			soc: e.soc,
			summary: e.summary,
			legend: e.legend,
			colors: e.colors,
			compact: e.compact,
			sell: e.sell,
			height: t
		}}
        @zephyr-period=${(e) => {
			e.stopPropagation(), this.period = e.detail;
		}}
      ></zephyr-prices-plan>
      ${this.expanded && this.view ? this.renderBig(this.view) : O}
    </ha-card>`;
	}
	eur(e) {
		return s(e, this.locale);
	}
	dayWord(e) {
		let t = Mt(e, Date.now(), this.timeZone);
		return t === 0 ? this.tr("card.today_short") : t === 1 ? this.tr("card.tomorrow_short") : r(this.locale, {
			weekday: "short",
			timeZone: this.timeZone
		}).format(new Date(e));
	}
	span(e, t) {
		let n = (e) => f(e, this.locale, this.timeZone);
		return `${this.dayWord(e)} ${n(e)}–${n(t)}`;
	}
	renderBig(e) {
		let t = e.quarters, n = t.length ? z(t) : -1, r = n >= 0 ? t[n] : void 0, i = qt(t, n), a = R(L(t, 0, this.timeZone)), o = R(L(t, 1, this.timeZone)), s = e.spread?.today ?? null, c = Date.now(), l = (e) => f(e, this.locale, this.timeZone), u = (e) => T`<span
          >${this.span(e.start, e.end)}${e.indicative ? T` <span class="muted">${this.tr("card.x_est")}</span>` : O}</span
        ><span>${this.eur(e.price)}</span>`, d = e.blocks.filter((e) => Date.parse(e.end) > c).slice(0, 3), p = T`<div class="zxstats">
        ${this.stat(this.tr("card.now"), r?.buy == null ? "–" : this.eur(r.buy), i ? this.tr("card.x_until", { time: l(i) }) : "")}
        ${a ? this.stat(this.tr("card.x_low_today"), this.eur(a.min.buy), this.tr("card.x_at", { time: l(a.min.start) }), "lo") : O}
        ${a ? this.stat(this.tr("card.x_high_today"), this.eur(a.max.buy), this.tr("card.x_at", { time: l(a.max.start) }), "hi") : O}
        ${a ? this.stat(this.tr("card.x_avg_today"), this.eur(a.avg), o ? this.tr("card.x_avg_tomorrow", { price: this.eur(o.avg) }) : this.tr("card.x_tomorrow_at")) : O}
        ${s ? this.stat(this.tr("card.x_spread"), this.eur(s.diff), this.tr("card.x_pays_from", { price: this.eur(s.break_even) })) : O}
      </div>
      <div class="zxsep"></div>
      <zephyr-prices-plan
        embedded
        style="--z-plot-h:220px"
        .view=${e}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        .timeZone=${this.timeZone}
        .period=${this.bigPeriod}
        .opts=${Sr[this.config.sell ?? "split"]}
        @zephyr-period=${(e) => {
			e.stopPropagation(), this.bigPeriod = e.detail;
		}}
      ></zephyr-prices-plan>
      <div class="zxsep"></div>
      <div class="zxcols">
        <div>
          <p class="zxh3">${this.tr("card.x_cheapest")}</p>
          <div class="zxkv">${Kt(t, c, "low").map(u)}</div>
        </div>
        <div>
          <p class="zxh3">${this.tr("card.x_dearest")}</p>
          <div class="zxkv">${Kt(t, c, "high").map(u)}</div>
        </div>
        <div>
          <p class="zxh3">${this.tr("card.x_battery_does")}</p>
          <div class="zxkv">
            ${d.length ? d.map((e) => T`<span>${this.tr(`action.${e.action}`)}</span
                        ><span>${this.span(e.start, e.end)}</span>`) : T`<span class="muted">${this.tr("card.x_no_blocks")}</span
                    ><span></span>`}
          </div>
        </div>
      </div>`;
		return this.renderExpanded(this.tr("card.x_prices_title"), "", p, e.tomorrow_known_at ? this.tr("card.x_prices_note_known", { time: l(e.tomorrow_known_at) }) : this.tr("card.x_prices_note"), this.tr("card.x_open_plan"));
	}
};
V([M({ attribute: !1 })], Z.prototype, "config", void 0), V([N()], Z.prototype, "view", void 0), V([N()], Z.prototype, "period", void 0), V([N()], Z.prototype, "bigPeriod", void 0), Z = V([h("zephyr-prices-card-body")], Z);
var xr = {
	title: "",
	buttons: !0,
	lane: !0,
	labels: !0,
	now_marker: !0,
	axis: !0,
	soc: !1,
	summary: !1,
	legend: !0,
	height: 220
}, Sr = {
	split: {
		...xr,
		sell: "split"
	},
	line: {
		...xr,
		sell: "line"
	},
	off: {
		...xr,
		sell: "off"
	}
};
function Cr(e, t) {
	if (e === null || Math.abs(e) < 5 || t <= 0) return {
		left: 50,
		width: 0,
		dir: null
	};
	let n = Math.min(50, Math.abs(e) / t * 50);
	return e < 0 ? {
		left: 50,
		width: n,
		dir: "deliver"
	} : {
		left: 50 - n,
		width: n,
		dir: "charge"
	};
}
function wr(e) {
	let t = e.filter((e) => e.soc != null && (e.capacity_kwh ?? 0) > 0), n = t.reduce((e, t) => e + t.capacity_kwh, 0);
	return {
		total: e.reduce((e, t) => e + (t.power_w ?? 0), 0),
		cap: e.reduce((e, t) => e + (t.capacity_kwh ?? 0), 0),
		packs: e.reduce((e, t) => e + t.packs.length, 0),
		soc: n ? t.reduce((e, t) => e + t.soc * t.capacity_kwh, 0) / n : null,
		cycles: e.map((e) => e.cycles).filter((e) => e != null)
	};
}
function Tr(e) {
	return Array.from({ length: e }, (e, t) => t + 1);
}
function Er(e) {
	let t = e.power_limits, n = t?.charge?.model ?? t?.charge?.reported ?? null, r = t?.deliver?.model ?? t?.deliver?.reported ?? null;
	return Math.max(n ?? 0, r ?? 0) || 800;
}
var Q = class extends X {
	constructor(...e) {
		super(...e), this.config = { type: "" };
	}
	get every() {
		return br;
	}
	async load() {
		this.view = await this.hass.callWS({ type: "zephyr/sets" });
	}
	async onExpand() {
		let [e, t] = await Promise.allSettled([this.hass.callWS({ type: "zephyr/plan" }), this.hass.callWS({ type: "zephyr/battery_days" })]);
		e.status === "fulfilled" && (this.plan = e.value), t.status === "fulfilled" && (this.days = t.value);
	}
	w(e) {
		return `${i(this.locale, { maximumFractionDigits: 0 }).format(Math.abs(Math.round(e)))} W`;
	}
	n(e, t = 1) {
		return i(this.locale, {
			minimumFractionDigits: t,
			maximumFractionDigits: t
		}).format(e);
	}
	render() {
		let e = this.view;
		if (!e) return T`<ha-card class="compact"
        >${this.error ? T`<p class="err">${this.error}</p>` : T`<div class="skel"></div>`}</ha-card
      >`;
		let t = e.sets, n = An(e), r = (e) => n[e.number] ?? this.tr("sets.set", { n: e.number }), { total: i, cap: a, packs: o, soc: s, cycles: c } = wr(t);
		return this.renderCompact(t, r, i, s, a, o, c, (e) => e === null || Math.abs(e) < 5 ? "idle" : e < 0 ? "del" : "chg");
	}
	renderCompact(e, t, n, r, i, a, o, s) {
		let c = this.config, l = e.map((e) => e.enclosure_temp).filter((e) => e != null), u = [o.length ? this.tr("card.cycles_n", { n: this.n(o.reduce((e, t) => e + t, 0)) }) : "", l.length ? `${Math.round(Math.max(...l))} °C` : ""].filter(Boolean).join(" · "), d = (e) => Math.abs(e) >= 5 ? this.tr(e < 0 ? "card.delivering" : "card.charging") : this.tr("card.idle"), f = (e) => e < 20 ? "var(--z-soc-low,#e06c6c)" : e < 50 ? "var(--z-soc-mid,#e3c45a)" : "var(--z-soc-good,#5fb37f)";
		return T`<ha-card
      class=${c.tap === "none" ? "compact" : "compact tap"}
      @click=${(e) => {
			e.composedPath().some((e) => e instanceof HTMLDialogElement) || this.tapCard(c.tap);
		}}
    >
      <div class="crow">
        <b class="ctitle">${c.title ?? this.tr("card.sets_title")}</b>
        <span class="muted small"
          >${r === null ? O : T`SoC <b class="csoc">${this.n(r, 0)} %</b> · `}<b
            class=${s(n)}
            >${this.w(n)}</b
          >
          ${d(n)}</span
        >
      </div>
      <div class="crow muted small">
        <span
          >${this.tr(e.length === 1 ? "card.sets_sub_1" : "card.sets_sub", {
			sets: e.length,
			packs: a,
			kwh: this.n(i)
		})}</span
        >
        <span>${u}</span>
      </div>
      ${e.map((e) => {
			let n = Cr(e.power_w, Er(e)), r = s(e.power_w);
			return T`<button type="button" class="cset">
          <span class="cname"
            >${t(e)}
            <span class="muted small"
              >·
              ${e.online ? this.tr(`card.state_${r}`).toLowerCase() : this.tr("card.offline")}</span
            ></span
          >
          <span class="cpw ${r}"
            >${e.power_w === null ? "–" : this.w(e.power_w)}</span
          >
          <span class="pbar thin" aria-hidden="true">
            <span class="mid"></span>
            ${n.dir ? T`<span class="f ${n.dir}" style=${`left:${n.left}%;width:${n.width}%`}></span>` : O}
          </span>
          ${c.packs !== !1 && e.packs.length ? T`<span class="chips">
                  ${e.packs.map((t, n) => T`<span class="chip"
                        ><i style=${`background:${f(t.soc)}`}></i
                        >${this.tr("card.pack", { n: Tr(e.packs.length)[n] })}
                        <b>${Math.round(t.soc)} %</b></span
                      >`)}
                </span>` : O}
        </button>`;
		})}
      ${this.expanded ? this.renderBig(e, t, n, r, i, a) : O}
    </ha-card>`;
	}
	limits(e) {
		let t = 0, n = 0, r = 0;
		for (let i of e) {
			let e = i.capacity_kwh ?? 0;
			e <= 0 || (t += e, n += (i.limits?.min ?? 10) * e, r += (i.limits?.max ?? 100) * e);
		}
		return t ? {
			min: n / t,
			max: r / t
		} : {
			min: 10,
			max: 100
		};
	}
	when(e) {
		let t = Mt(e, Date.now(), this.timeZone), n = f(e, this.locale, this.timeZone);
		return t === 0 ? `${this.tr("card.today_short")} ${n}` : t === -1 ? `${this.tr("card.x_yesterday")} ${n}` : `${p(e, this.locale, this.timeZone)} ${n}`;
	}
	pctText(e) {
		return `${this.n(e, 0)} %`;
	}
	renderBig(e, t, n, r, i, a) {
		let o = this.limits(e), s = hr({
			soc: r,
			battery_w: n,
			capacity_kwh: i,
			min_soc: o.min,
			max_soc: o.max
		}), c = e.reduce((e, t) => e + (t.energy_kwh ?? 0), 0), l = this.days?.week, u = l?.efficiency_meter ?? l?.efficiency_sets ?? l?.efficiency ?? null, d = l?.efficiency_meter == null ? this.tr("card.x_eff_week") : this.tr("card.x_eff_meter"), p = e.map((e) => e.cycles).reduce((e, t) => e + (t ?? 0), 0), m = this.days?.sets ?? [], h = (e) => e === null || Math.abs(e) < 5 ? "idle" : e < 0 ? "del" : "chg", g = s ? f(new Date(Date.now() + s.minutes * 6e4).toISOString(), this.locale, this.timeZone) : null, _ = T`<div class="zxstats">
        ${this.stat(this.tr("card.x_charge"), r === null ? "–" : this.pctText(r), `${this.n(c)} kWh`)}
        ${this.stat(this.tr("card.x_power"), this.w(n), this.tr(h(n) === "del" ? "card.delivering" : h(n) === "chg" ? "card.charging" : "card.idle"), h(n))}
        ${s && g ? this.stat(this.tr(s.kind === "empty" ? "card.x_empty" : "card.x_full"), `± ${g}`, this.tr("card.x_at_this_power")) : O}
        ${u === null ? O : this.stat(this.tr("card.x_eff"), this.pctText(u), d)}
        ${p ? this.stat(this.tr("card.cycles"), this.n(p, 0), e.length > 1 ? e.filter((e) => e.cycles != null).map((e) => `${t(e)} ${this.n(e.cycles, 0)}`).join(" · ") : "") : O}
      </div>
      ${this.plan?.quarters.length ? T`<div class="zxsep"></div>
              ${this.socChart(this.plan, o)}` : O}
      <div class="zxsep"></div>
      <div class="zxsets">
        ${e.map((e) => {
			let n = m.find((t) => t.number === e.number), r = n ? n.efficiency_meter ?? n.efficiency : null, i = !n || In(n), a = e.power_limits, o = a?.charge?.reported ?? a?.charge?.model ?? null, s = a?.deliver?.reported ?? a?.deliver?.model ?? null, c = h(e.power_w);
			return T`<div class="zxset">
            <div class="zxst">
              <b>${t(e)} · ${e.model}</b>
              <span class="zxpill ${c}"
                >${e.online ? c === "idle" ? this.tr("card.idle") : `${this.tr(c === "del" ? "card.delivering" : "card.charging")} ${this.w(e.power_w)}` : this.tr("card.offline")}</span
              >
            </div>
            <div class="obar">
              <i style="width:${Math.max(0, Math.min(100, e.soc ?? 0))}%"></i>
            </div>
            <div class="zxkv">
              <span class="muted">${this.tr("card.x_charge")}</span
              ><span
                >${e.soc == null ? "–" : this.pctText(e.soc)}${e.energy_kwh != null && e.capacity_kwh != null ? ` · ${this.tr("card.x_kwh_of", {
				kwh: this.n(e.energy_kwh),
				cap: this.n(e.capacity_kwh)
			})}` : ""}</span
              >
              ${o !== null || s !== null ? T`<span class="muted">${this.tr("card.x_limits")}</span
                      ><span
                        >${this.tr("card.x_limits_w", {
				charge: o === null ? "–" : this.w(o),
				deliver: s === null ? "–" : this.w(s)
			})}</span
                      >` : O}
              ${r == null ? O : T`<span class="muted">${this.tr("card.x_eff")}</span
                      ><span class=${i ? "" : "muted"}
                        >${this.pctText(r)}${!i && n?.efficiency_days != null ? ` ${this.tr("card.x_days_of", { n: n.efficiency_days })}` : ""}</span
                      >`}
              ${e.last_full ? T`<span class="muted">${this.tr("card.x_last_full")}</span><span>${this.when(e.last_full)}</span>` : O}
              ${e.enclosure_temp == null ? O : T`<span class="muted">${this.tr("card.x_temp")}</span><span>${this.n(e.enclosure_temp, 0)} °C</span>`}
            </div>
            ${e.packs.length ? T`<div class="zxpacks">
                    ${e.packs.map((t, n) => T`<span class="zxpk"
                          ><span class="muted"
                            >${this.tr("card.pack", { n: Tr(e.packs.length)[n] })}</span
                          ><b
                            >${this.pctText(t.soc)}${t.temp == null ? "" : ` · ${this.n(t.temp, 0)} °C`}</b
                          ></span
                        >`)}
                  </div>` : O}
          </div>`;
		})}
      </div>`, v = e.some((e) => {
			let t = m.find((t) => t.number === e.number);
			return t && (t.efficiency_meter ?? t.efficiency) != null && !In(t);
		});
		return this.renderExpanded(this.config.title ?? this.tr("card.sets_title"), this.tr(e.length === 1 ? "card.sets_sub_1" : "card.sets_sub", {
			sets: e.length,
			packs: a,
			kwh: this.n(i)
		}), _, v ? this.tr("card.x_eff_grey") : "", this.tr("card.x_open_sets"));
	}
	socChart(e, t) {
		let n = e.quarters, r = n.length, i = z(n), a = bt(n, e.soc_now), o = yt(n, e.soc_now), s = vt(n, 6, this.timeZone), c = (e) => `${e / r * 100}%`;
		return T`<p class="zxh3">${this.tr("card.x_soc_title")}</p>
      <div class="zxsoc">
        <div class="zxyax" aria-hidden="true">
          <span>100 %</span><span>50 %</span><span>0 %</span>
        </div>
        <div class="zxplot">
          <div class="zxlim" style="top:${100 - t.max}%">
            <span
              >${this.tr("card.x_max", { pct: this.pctText(t.max) })}</span
            >
          </div>
          <div class="zxlim" style="top:${100 - t.min}%">
            <span
              >${this.tr("card.x_min", { pct: this.pctText(t.min) })}</span
            >
          </div>
          <svg
            viewBox="0 0 ${r} 100"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            ${a.map((e) => E`<polyline class="m" points=${e}></polyline>`)}
            ${o ? E`<polyline class="p" points=${o}></polyline>` : O}
          </svg>
          ${i >= 0 ? T`<div class="zxnow" style="left:${c(i)}"></div>` : O}
        </div>
        <div class="zxticks" aria-hidden="true">
          ${s.map((e) => T`<span style="left:${c(e)}">${f(n[e].start, this.locale, this.timeZone)}</span>`)}
        </div>
      </div>
      <div class="zxlegend muted">
        <span><i class="ln"></i>${this.tr("card.x_measured")}</span>
        <span><i class="ln dash"></i>${this.tr("card.x_planned")}</span>
      </div>`;
	}
	static {
		this.styles = [...X.styles, b`
      ha-card.compact {
        padding: 12px 14px;
      }
      .crow {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        gap: 4px 12px;
        flex-wrap: wrap;
      }
      .ctitle {
        font-size: 14px;
      }
      .csoc {
        font-family: var(--z-font-head);
        font-size: 16px;
        color: var(--z-text);
      }
      .cset {
        all: unset;
        cursor: pointer;
        display: grid;
        grid-template-columns: 1fr auto;
        gap: 4px 10px;
        align-items: center;
        padding: 8px 0 2px;
        margin-top: 6px;
        border-top: 1px solid var(--z-border);
        width: 100%;
      }
      .cset:focus-visible {
        outline: 2px solid var(--z-charge);
      }
      .cname {
        font-weight: 600;
        min-width: 0;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }
      .cname .muted {
        font-weight: 400;
      }
      .cpw {
        font-family: var(--z-font-head);
        font-size: 16px;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
      }
      .pbar.thin {
        grid-column: 1 / -1;
        display: block;
        height: 5px;
        margin: 0;
      }
      .chips {
        grid-column: 1 / -1;
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        margin-top: 2px;
      }
      .chip {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        font-size: 12px;
        padding: 3px 8px;
        border-radius: 999px;
        background: var(--z-track);
      }
      .chip i {
        width: 8px;
        height: 8px;
        border-radius: 2px;
      }
      .small {
        font-size: 13px;
      }
      .del {
        color: var(--z-deliver);
      }
      .chg {
        color: var(--z-charge);
      }
      .idle {
        color: var(--z-muted);
      }
      .pbar {
        position: relative;
        background: var(--z-track);
        border-radius: 999px;
      }
      .pbar .mid {
        position: absolute;
        left: 50%;
        top: -2px;
        bottom: -2px;
        width: 2px;
        background: var(--z-muted);
        opacity: 0.6;
      }
      .pbar .f {
        position: absolute;
        top: 0;
        bottom: 0;
        border-radius: 999px;
      }
      .pbar .f.deliver {
        background: var(--z-deliver);
      }
      .pbar .f.charge {
        background: var(--z-charge);
      }
      .skel {
        height: 180px;
        border-radius: 12px;
        background: var(--z-track);
      }
      .zxsets {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
        gap: 14px;
      }
      .zxset {
        border: 1px solid var(--z-border);
        border-radius: 12px;
        padding: 12px 14px;
      }
      .zxst {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        flex-wrap: wrap;
        gap: 4px 10px;
      }
      .zxpill {
        font-size: 12px;
        border-radius: 999px;
        padding: 1px 8px;
        background: var(--z-track);
      }
      .obar {
        position: relative;
        height: 8px;
        border-radius: 999px;
        background: var(--z-track);
        overflow: hidden;
        margin: 8px 0 10px;
      }
      .obar i {
        position: absolute;
        inset: 0 auto 0 0;
        border-radius: 999px;
        background: var(--z-soc-good, #5fb37f);
      }
      .zxpacks {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
        gap: 6px;
        margin-top: 10px;
      }
      .zxpk {
        display: flex;
        justify-content: space-between;
        gap: 6px;
        border: 1px solid var(--z-border);
        border-radius: 8px;
        padding: 4px 8px;
        font-size: 12px;
        white-space: nowrap;
      }
      .zxsoc {
        position: relative;
        padding-left: 40px;
      }
      .zxyax {
        position: absolute;
        left: 0;
        top: 0;
        height: 120px;
        width: 36px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        text-align: right;
        font-size: 11px;
        color: var(--z-muted);
      }
      .zxplot {
        position: relative;
        height: 120px;
        border-bottom: 1px solid var(--z-border);
      }
      .zxplot svg {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
        overflow: visible;
      }
      .zxplot polyline {
        fill: none;
        stroke: var(--z-soc-good, #5fb37f);
        stroke-width: 2px;
        vector-effect: non-scaling-stroke;
      }
      .zxplot polyline.p {
        stroke-dasharray: 5 4;
      }
      .zxlim {
        position: absolute;
        left: 0;
        right: 0;
        border-top: 1px dashed var(--z-border);
      }
      .zxlim span {
        position: absolute;
        right: 2px;
        bottom: 1px;
        font-size: 11px;
        color: var(--z-muted);
      }
      .zxnow {
        position: absolute;
        top: -4px;
        bottom: 0;
        width: 2px;
        background: var(--z-text);
      }
      .zxticks {
        position: relative;
        height: 18px;
        font-size: 11px;
        color: var(--z-muted);
      }
      .zxticks span {
        position: absolute;
        top: 3px;
        transform: translateX(-50%);
        white-space: nowrap;
      }
      .zxlegend {
        display: flex;
        gap: 16px;
        font-size: 12px;
        margin-top: 4px;
      }
      .zxlegend .ln {
        display: inline-block;
        width: 14px;
        border-top: 2px solid var(--z-soc-good, #5fb37f);
        vertical-align: 3px;
        margin-right: 6px;
      }
      .zxlegend .ln.dash {
        border-top-style: dashed;
      }
    `];
	}
};
V([M({ attribute: !1 })], Q.prototype, "config", void 0), V([N()], Q.prototype, "view", void 0), V([N()], Q.prototype, "plan", void 0), V([N()], Q.prototype, "days", void 0), Q = V([h("zephyr-sets-card-body")], Q);
function Dr(e, t = [
	"expand",
	"panel",
	"none"
]) {
	return {
		name: "tap",
		selector: { select: {
			mode: "dropdown",
			options: t.map((t) => ({
				value: t,
				label: P(e, `card.opt.tap_${t}`)
			}))
		} }
	};
}
var Or = class extends j {
	data(e) {
		return e;
	}
	clean(e) {
		return e;
	}
	get uiLang() {
		return nt(this.hass?.locale?.language ?? this.hass?.language);
	}
	render() {
		return !this.hass || !this.config ? T`` : T`<ha-form
      .hass=${this.hass}
      .data=${this.data(this.config)}
      .schema=${this.schema()}
      .computeLabel=${(e) => this.label(e.name)}
      @value-changed=${(e) => this.dispatchEvent(new CustomEvent("config-changed", {
			detail: { config: this.clean(e.detail.value) },
			bubbles: !0,
			composed: !0
		}))}
    ></ha-form>`;
	}
};
V([M({ attribute: !1 })], Or.prototype, "hass", void 0), V([M({ attribute: !1 })], Or.prototype, "config", void 0);
var kr = class extends Or {
	data(e) {
		let t = on({
			...e,
			height: e.height
		});
		return {
			...e,
			buttons: e.buttons ?? !1,
			lane: t.lane,
			soc: t.soc,
			compact: e.compact ?? !1,
			labels: t.labels,
			now_marker: t.now,
			axis: t.axis,
			summary: t.summary,
			legend: t.legend,
			colors: e.colors ?? "price",
			height: e.height ?? 96,
			tap: e.tap ?? "expand",
			sell: e.sell ?? "split"
		};
	}
	clean(e) {
		let t = { ...e }, n = this.data({
			type: e.type,
			compact: e.compact,
			height: e.height
		});
		for (let e of Object.keys(n)) e !== "type" && t[e] === n[e] && delete t[e];
		if (e.compact) {
			for (let e of [
				"labels",
				"axis",
				"summary",
				"legend",
				"soc"
			]) delete t[e];
			t.compact = !0;
		}
		return t;
	}
	schema() {
		let e = (e) => P(this.uiLang, e), t = this.config?.compact === !0, n = (e) => t ? [] : [e];
		return [
			{
				name: "title",
				selector: { text: {} }
			},
			{
				name: "period",
				selector: { select: {
					mode: "dropdown",
					options: [
						{
							value: "today",
							label: e("plan.today")
						},
						{
							value: "tomorrow",
							label: e("plan.tomorrow")
						},
						{
							value: "both",
							label: e("plan.both")
						}
					]
				} }
			},
			Dr(this.uiLang),
			{
				name: "group_content",
				type: "expandable",
				flatten: !0,
				schema: [
					{
						name: "buttons",
						selector: { boolean: {} }
					},
					{
						name: "lane",
						selector: { boolean: {} }
					},
					...n({
						name: "soc",
						selector: { boolean: {} }
					})
				]
			},
			{
				name: "group_look",
				type: "expandable",
				flatten: !0,
				schema: [
					{
						name: "compact",
						selector: { boolean: {} }
					},
					...n({
						name: "labels",
						selector: { boolean: {} }
					}),
					{
						name: "now_marker",
						selector: { boolean: {} }
					},
					...n({
						name: "axis",
						selector: { boolean: {} }
					}),
					...n({
						name: "summary",
						selector: { boolean: {} }
					}),
					...n({
						name: "legend",
						selector: { boolean: {} }
					}),
					{
						name: "colors",
						selector: { select: {
							mode: "dropdown",
							options: [
								{
									value: "price",
									label: e("card.opt.colors_price")
								},
								{
									value: "action",
									label: e("card.opt.colors_action")
								},
								{
									value: "mono",
									label: e("card.opt.colors_mono")
								}
							]
						} }
					},
					{
						name: "sell",
						selector: { select: {
							mode: "dropdown",
							options: [
								{
									value: "split",
									label: e("card.opt.sell_split")
								},
								{
									value: "line",
									label: e("card.opt.sell_line")
								},
								{
									value: "off",
									label: e("card.opt.sell_off")
								}
							]
						} }
					},
					{
						name: "height",
						selector: { number: {
							min: 60,
							max: 480,
							step: 10,
							unit_of_measurement: "px"
						} }
					}
				]
			}
		];
	}
	label(e) {
		return P(this.uiLang, `card.opt.${e}`);
	}
};
kr = V([h("zephyr-prices-card-editor-body")], kr);
var Ar = class extends Or {
	data(e) {
		return {
			...e,
			tap: e.tap ?? "expand"
		};
	}
	clean(e) {
		let t = { ...e };
		return t.tap === "expand" && delete t.tap, t;
	}
	schema() {
		return [
			{
				name: "title",
				selector: { text: {} }
			},
			{
				name: "packs",
				selector: { boolean: {} }
			},
			Dr(this.uiLang)
		];
	}
	label(e) {
		return P(this.uiLang, `card.opt.${e}`);
	}
};
Ar = V([h("zephyr-sets-card-editor-body")], Ar);
var $ = class extends X {
	constructor(...e) {
		super(...e), this.config = { type: "" }, this.subscribing = !1, this.planAt = 0;
	}
	get every() {
		return br;
	}
	disconnectedCallback() {
		super.disconnectedCallback();
		let e = this.unsub;
		this.unsub = void 0, e?.();
	}
	async subscribe() {
		if (!(this.unsub || this.subscribing || !this.hass)) {
			this.subscribing = !0;
			try {
				this.unsub = await this.hass.connection.subscribeMessage((e) => {
					e.type === "now" ? this.now = e.data : this.unsub = void 0;
				}, { type: "zephyr/subscribe" });
			} finally {
				this.subscribing = !1;
			}
		}
	}
	async load() {
		await this.subscribe(), this.sets = await this.hass.callWS({ type: "zephyr/sets" }), Date.now() - this.planAt > yr && (this.planAt = Date.now(), this.plan = await this.hass.callWS({ type: "zephyr/plan" }));
	}
	w(e) {
		return `${i(this.locale, { maximumFractionDigits: 0 }).format(Math.abs(Math.round(e)))} W`;
	}
	k(e) {
		return `${i(this.locale, {
			minimumFractionDigits: 1,
			maximumFractionDigits: 1
		}).format(e)} kWh`;
	}
	clock(e) {
		return r(this.locale, {
			hour: "2-digit",
			minute: "2-digit",
			timeZone: this.timeZone
		}).format(new Date(e));
	}
	render() {
		let e = this.now;
		if (!e) return T`<ha-card
        >${this.error ? T`<p class="err">${this.error}</p>` : T`<div class="skel"></div>`}</ha-card
      >`;
		let t = pr(e, "computed").paths, n = (t.solar_house ?? 0) + (t.battery_house ?? 0) + (t.grid_house ?? 0), r = e.battery_w ?? 0, a = e.grid_w ?? 0, o = this.plan ? vr(this.plan.quarters ?? [], /* @__PURE__ */ new Date(), this.timeZone) : null, s = hr(e), c = this.sets?.sets ?? [], l = this.sets ? An(this.sets) : {}, u = e.plan?.next, d = e.plan?.price_now?.import, f = this.config.next !== !1 && u, p = (e, t, n) => Math.abs(e) < 5 ? "" : e > 0 ? t : n, m = (e) => `${Math.round(e)} %`;
		return T`<ha-card>
      ${this.config.title ? T`<h2>${this.config.title}</h2>` : O}
      <div class="ogrid">
        <div>
          <span class="k">${this.tr("card.ov_use")}</span>
          <span class="v use">${this.w(n)}</span>
        </div>
        <div>
          <span class="k">${this.tr("card.ov_sun")}</span>
          <span class="v sun">${this.w(e.solar_w ?? 0)}</span>
          ${o != null && o >= .05 ? T`<span class="s">${this.tr("card.ov_sun_rest", { kwh: this.k(o) })}</span>` : O}
        </div>
        <div>
          <span class="k">${this.tr("card.ov_battery")}</span>
          <span class="v ${p(r, "chg", "del")}">${this.w(r)}</span>
          <span class="s"
            >${Math.abs(r) < 5 ? this.tr("card.idle") : this.tr(r > 0 ? "card.charging" : "card.delivering")}</span
          >
        </div>
        <div>
          <span class="k">${this.tr("card.ov_grid")}</span>
          <span class="v ${p(a, "imp", "exp")}">${this.w(a)}</span>
          <span class="s"
            >${Math.abs(a) < 5 ? "" : this.tr(a > 0 ? "card.ov_import" : "card.ov_export")}</span
          >
        </div>
      </div>
      <div class="osep"></div>
      <div class="orow">
        <span
          >${this.tr("card.ov_battery")} ·
          ${c.length > 1 ? T`${this.tr("card.ov_sets", { n: c.length })} · ` : O}${e.capacity_kwh == null ? "" : this.k(e.capacity_kwh)}</span
        >
        <span
          >${e.soc == null ? "–" : T`<b class="soc">${m(e.soc)}</b>`}${s ? T` ·
                ${this.tr(s.kind === "empty" ? "card.ov_empty_at" : "card.ov_full_at", { time: this.clock(new Date(Date.now() + s.minutes * 6e4).toISOString()) })}` : O}</span
        >
      </div>
      <div class="obar">
        <i style="width:${Math.max(0, Math.min(100, e.soc ?? 0))}%"></i>
        <span class="omin" style="left:${e.min_soc}%"></span>
      </div>
      ${c.length > 1 ? c.map((e) => T`<div class="oset">
                  <span
                    >${l[e.number] ?? this.tr("sets.set", { n: e.number })}</span
                  >
                  <span
                    >${e.soc == null ? "–" : m(e.soc)}${e.power_w != null && Math.abs(e.power_w) >= 5 ? T` ·
                            <span class=${e.power_w > 0 ? "chg" : "del"}
                              >${this.w(e.power_w)}</span
                            >` : O}</span
                  >
                  <div class="obar thin">
                    <i
                      style="width:${Math.max(0, Math.min(100, e.soc ?? 0))}%"
                    ></i>
                  </div>
                </div>`) : c.length === 1 && c[0].packs.length > 1 ? T`<div class="ochips">
                ${c[0].packs.map((e) => T`<span class="ochip">A${e.number} <b>${m(e.soc)}</b></span>`)}
              </div>` : O}
      ${f ? T`<div class="onext">
              <span class="muted">${this.tr("card.ov_next")}</span>
              <span
                ><b
                  >${this.clock(u.start)} ·
                  ${this.tr(`card.ov_act_${u.action}`)}</b
                >${d == null ? O : T`<span class="muted">
                        ·
                        ${this.tr("card.ov_price_now", { price: i(this.locale, {
			style: "currency",
			currency: "EUR"
		}).format(d) })}</span
                      >`}</span
              >
            </div>` : O}
    </ha-card>`;
	}
	static {
		this.styles = [...X.styles, b`
      .ogrid {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 12px 16px;
      }
      .ogrid div {
        display: flex;
        flex-direction: column;
        min-width: 0;
      }
      .k {
        color: var(--z-muted);
        font-size: 13px;
      }
      .v {
        font-family: var(--z-font-head);
        font-size: 22px;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
        line-height: 1.15;
      }
      .s {
        color: var(--z-muted);
        font-size: 12px;
      }
      .use {
        color: var(--z-charge);
      }
      .sun {
        color: var(--z-solar);
      }
      .chg {
        color: var(--z-charge);
      }
      .del {
        color: var(--z-deliver);
      }
      .imp {
        color: var(--z-import);
      }
      .exp {
        color: var(--z-export);
      }
      .soc {
        color: var(--z-export);
      }
      .osep {
        border-top: 1px solid var(--z-border);
        margin: 14px 0 10px;
      }
      .orow,
      .oset,
      .onext {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        gap: 10px;
        font-variant-numeric: tabular-nums;
      }
      .oset {
        flex-wrap: wrap;
        margin-top: 6px;
        font-size: 14px;
      }
      .obar {
        position: relative;
        height: 8px;
        border-radius: 5px;
        background: var(--z-track);
        margin: 8px 0 10px;
        overflow: hidden;
        flex-basis: 100%;
      }
      .obar.thin {
        height: 6px;
        margin: 3px 0 0;
      }
      .obar i {
        position: absolute;
        inset: 0 auto 0 0;
        border-radius: 5px;
        background: var(--z-export);
      }
      .omin {
        position: absolute;
        top: 0;
        bottom: 0;
        width: 2px;
        background: var(--z-muted);
      }
      .ochips {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(64px, 1fr));
        gap: 6px;
      }
      .ochip {
        border: 1px solid var(--z-border);
        border-radius: 8px;
        padding: 3px 0;
        text-align: center;
        font-size: 12px;
        color: var(--z-muted);
      }
      .ochip b {
        color: var(--z-text);
        font-weight: 600;
      }
      .onext {
        margin-top: 10px;
        font-size: 13px;
        white-space: nowrap;
      }
      .skel {
        height: 180px;
      }
    `];
	}
};
V([M({ attribute: !1 })], $.prototype, "config", void 0), V([N()], $.prototype, "now", void 0), V([N()], $.prototype, "sets", void 0), V([N()], $.prototype, "plan", void 0), $ = V([h("zephyr-overview-card-body")], $);
var jr = class extends Or {
	schema() {
		return [{
			name: "title",
			selector: { text: {} }
		}, {
			name: "next",
			selector: { boolean: {} }
		}];
	}
	data(e) {
		return {
			...e,
			next: e.next !== !1
		};
	}
	label(e) {
		return P(this.uiLang, `card.opt.${e}`);
	}
};
jr = V([h("zephyr-overview-card-editor-body")], jr);
function Mr(e, t) {
	let n = ur(e);
	return t ? n.map((e) => e.filter((e) => e.w >= 1)).filter((e) => e.length) : n;
}
var Nr = class extends X {
	constructor(...e) {
		super(...e), this.config = { type: "" }, this.steady = new gr(), this.subscribing = !1;
	}
	get every() {
		return br;
	}
	disconnectedCallback() {
		super.disconnectedCallback();
		let e = this.unsub;
		this.unsub = void 0, e?.();
	}
	async load() {
		if (!(this.unsub || this.subscribing || !this.hass)) {
			this.subscribing = !0;
			try {
				this.unsub = await this.hass.connection.subscribeMessage((e) => {
					e.type === "now" ? this.now = e.data : this.unsub = void 0;
				}, { type: "zephyr/subscribe" });
			} finally {
				this.subscribing = !1;
			}
		}
	}
	w(e) {
		return `${i(this.locale, { maximumFractionDigits: 0 }).format(Math.round(e))} W`;
	}
	render() {
		let e = this.now, t = this.config, n = t.tap === "none" ? "none" : "panel";
		if (!e) return T`<ha-card
        >${this.error ? T`<p class="err">${this.error}</p>` : T`<div class="skel"></div>`}</ha-card
      >`;
		let r = e.action ?? "standby", i = dr(e), a = i !== null && Math.abs(i) >= 10 ? this.w(Math.abs(i)).replace(" ", "\xA0") : "", o = e.action ? this.tr(`action.${r}`) : this.tr("now.waiting"), s = !!(e.action && a), c = s ? this.steady.widest("power", a) : "", l = this.steady.widest("title", s ? `${o} · ${a}` : o), u = e.grid_w === null ? [] : Mr(pr(e, "computed").paths, t.hide_zero === !0), d = e.grid_w === null ? null : cr(e.grid_w, this.locale), f = d ? this.tr(`now.p1_${d.kind}`) : "", p = t.note !== !1, m = p ? $n(e.excluded, this.uiLang, this.locale) : null, h = p ? sr(e.reason_code) : "hide";
		return T`<ha-card
      class=${n === "none" ? "" : "tap"}
      @click=${(e) => {
			e.composedPath().some((e) => e instanceof HTMLDialogElement) || this.tapCard(n);
		}}
    >
      <div class="nlabel">
        <span class="dot" style="background:${B(r)}"></span
        >${t.title ?? this.tr("now.title")}
      </div>
      <div class="ntop">
        <b class="nbig steady-title" data-room=${l}
          ><span
            >${o}${s ? T` · <span class="steady" data-room=${c}>${a}</span>` : O}</span
          ></b
        >
        ${d ? T`<div class="p1 ${d.kind}">
                <strong
                  class="steady"
                  data-room=${this.steady.widest("p1", d.text)}
                  >${d.text}</strong
                >
                <span
                  class="steady"
                  data-room=${this.steady.widest("p1_label", f)}
                  >${f}</span
                >
              </div>` : O}
      </div>
      ${u.length ? T`<table class="nowrows">
              ${u.map((e, t) => T`<tbody class=${t ? "out" : ""}>
                    ${e.map((e) => this.row(e))}
                  </tbody>`)}
            </table>` : O}
      ${m ? T`<p class=${m.allowed ? "airco allowed" : "airco"}>
              ${m.text}${m.detail ? T`<span class="adetail">${m.detail}</span>` : O}
            </p>` : O}
      ${h !== "hide" && e.reason ? T`<p class=${h === "warn" ? "nownote warn" : "nownote"}>
              ${e.reason[this.uiLang]}
            </p>` : O}
    </ha-card>`;
	}
	row(e) {
		return T`<tr class=${e.w >= 1 ? "" : "zero"}>
      <th scope="row">
        <span class="sw" style="background:${Pr[e.from]}"></span
        >${this.tr(`house.src_${e.from}`)} → ${this.tr(`house.dst_${e.to}`)}
      </th>
      <td>${this.w(e.w)}</td>
    </tr>`;
	}
	static {
		this.styles = [
			...X.styles,
			_r,
			b`
      ha-card {
        padding: 14px 16px;
      }
      .nlabel {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 12px;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: var(--z-muted);
      }
      .dot {
        width: 9px;
        height: 9px;
        border-radius: 50%;
        flex: none;
      }
      .ntop {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 12px;
        margin: 6px 0 10px;
      }
      .nbig {
        font-family: var(--z-font-head);
        font-size: 24px;
        line-height: 1.2;
      }
      .p1 {
        flex: none;
        text-align: right;
        line-height: 1.15;
        white-space: nowrap;
      }
      .p1 strong {
        display: grid;
        font-family: var(--z-font-head);
        font-size: 20px;
        font-variant-numeric: tabular-nums;
      }
      .p1 span {
        font-size: 12px;
        color: var(--z-muted);
      }
      .p1.import strong {
        color: var(--z-import);
      }
      .p1.export strong {
        color: var(--z-export);
      }
      .nowrows {
        width: 100%;
        border-collapse: collapse;
        font-variant-numeric: tabular-nums;
        font-size: 14px;
      }
      .nowrows th {
        text-align: left;
        font-weight: 400;
        padding: 2px 0;
        white-space: nowrap;
      }
      .nowrows td {
        text-align: right;
        padding: 2px 0;
        white-space: nowrap;
      }
      .nowrows tbody.out tr:first-child th,
      .nowrows tbody.out tr:first-child td {
        border-top: 1px solid var(--z-border);
        padding-top: 6px;
      }
      .nowrows tbody:not(.out) tr:last-child th,
      .nowrows tbody:not(.out) tr:last-child td {
        padding-bottom: 6px;
      }
      .nowrows tr.zero {
        color: var(--z-muted);
        opacity: 0.75;
      }
      .nowrows .sw {
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 2px;
        margin-right: 8px;
      }
      .airco {
        margin: 10px 0 0;
        font-size: 14px;
        font-weight: 600;
        line-height: 1.5;
      }
      .airco.allowed {
        font-weight: 400;
        color: var(--z-muted);
      }
      .airco .adetail {
        display: block;
        font-size: 13px;
        font-weight: 400;
        color: var(--z-muted);
      }
      .nownote {
        margin: 10px 0 0;
        font-size: 13px;
        color: var(--z-muted);
      }
      .nownote.warn {
        color: var(--z-warn-text);
      }
      .skel {
        height: 220px;
        border-radius: 12px;
        background: var(--z-track);
      }
    `
		];
	}
};
V([M({ attribute: !1 })], Nr.prototype, "config", void 0), V([N()], Nr.prototype, "now", void 0), Nr = V([h("zephyr-now-card-body")], Nr);
var Pr = {
	sun: "var(--z-solar)",
	grid: "var(--z-import)",
	batt: "var(--z-deliver)"
}, Fr = class extends Or {
	schema() {
		return [
			{
				name: "title",
				selector: { text: {} }
			},
			{
				name: "hide_zero",
				selector: { boolean: {} }
			},
			{
				name: "note",
				selector: { boolean: {} }
			},
			Dr(this.uiLang, ["panel", "none"])
		];
	}
	data(e) {
		return {
			...e,
			hide_zero: e.hide_zero === !0,
			note: e.note !== !1,
			tap: e.tap ?? "panel"
		};
	}
	clean(e) {
		let t = { ...e };
		return t.hide_zero || delete t.hide_zero, t.note !== !1 && delete t.note, t.tap === "panel" && delete t.tap, t;
	}
	label(e) {
		return P(this.uiLang, `card.opt.${e}`);
	}
};
Fr = V([h("zephyr-now-card-editor-body")], Fr);
export { Nr as ZephyrNowCardBody, Fr as ZephyrNowCardEditorBody, $ as ZephyrOverviewCardBody, jr as ZephyrOverviewCardEditorBody, Z as ZephyrPricesCardBody, kr as ZephyrPricesCardEditorBody, Q as ZephyrSetsCardBody, Ar as ZephyrSetsCardEditorBody, Mr as nowCardRows, Tr as packNumbers, Cr as powerBar, wr as setsSummary, vr as solarRestToday };
