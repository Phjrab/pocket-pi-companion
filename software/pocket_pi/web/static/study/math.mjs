const DELIMITER = /\$\$([\s\S]+?)\$\$|(?<!\\)\$([^$\n]+?)\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)/g;
let katex;

export function showStudyMath(element, answer) {
    element.textContent = answer;
    const formulas = [...answer.matchAll(DELIMITER)];
    if (!formulas.length) return;
    katex ??= import("./vendor/katex-0.19.1.min.js").then(() => globalThis.katex);
    void katex.then(renderer => {
        if (!renderer || !element.isConnected || element.textContent !== answer) return;
        const fragment = document.createDocumentFragment();
        let start = 0;
        for (const match of formulas) {
            fragment.append(answer.slice(start, match.index));
            const tex = match.slice(1).find(value => value !== undefined);
            const node = document.createElement("span");
            const block = Boolean(match[1] ?? match[3]);
            node.className = block ? "study-formula study-formula-block" : "study-formula";
            try {
                renderer.render(tex, node, { output: "mathml", displayMode: block, trust: false, maxExpand: 150, maxSize: 8 });
                fragment.append(node);
            } catch {
                fragment.append(match[0]);
            }
            start = match.index + match[0].length;
        }
        fragment.append(answer.slice(start));
        element.replaceChildren(fragment);
    }).catch(() => {});
}
