#!/usr/bin/env node
/* Lista as instruções de nível superior de um script (nome(s) declarado(s) e intervalo de caracteres), usando o acorn.
   Lê o código no stdin e escreve JSON em stdout: [{"start":..,"end":..,"tipo":"function|var","nomes":[..]}].
   Usado por patch_sem_exemplos.py para remover declarações exatas, sem depender de regex sobre código JavaScript.
   Uso: NODE_PATH=/opt/node-tools/node_modules node js_toplevel.js < script.js */
const acorn = require("acorn");
let src = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (d) => (src += d));
process.stdin.on("end", () => {
  const ast = acorn.parse(src, { ecmaVersion: "latest", sourceType: "script", allowReturnOutsideFunction: true });
  const out = [];
  for (const n of ast.body) {
    if (n.type === "FunctionDeclaration") out.push({ start: n.start, end: n.end, tipo: "function", nomes: [n.id.name] });
    else if (n.type === "VariableDeclaration") {
      const nomes = [];
      for (const d of n.declarations) if (d.id.type === "Identifier") nomes.push(d.id.name);
      out.push({ start: n.start, end: n.end, tipo: "var", nomes, total: n.declarations.length });
    }
  }
  process.stdout.write(JSON.stringify(out));
});
