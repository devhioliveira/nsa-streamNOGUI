const express = require("express");
const path = require("path");
const fs = require("fs");

const app = express();
const PORT = process.env.PORT || 80;

const ROOT_DIR = __dirname;
const SRC_DIR = path.join(ROOT_DIR, "src");

app.use("/src", express.static(SRC_DIR));

app.get("/Inicio.mp4", (req, res) => {
    res.sendFile(path.join(ROOT_DIR, "Inicio.mp4"));
});

app.get("/", (req, res) => {
    res.sendFile(path.join(ROOT_DIR, "index.html"));
});

app.get("/:page", (req, res) => {
    const pageName = req.params.page;

    // Bloqueia path traversal
    if (pageName.includes("..") || pageName.includes("/")) {
        return res.status(400).send("Requisição inválida.");
    }

    const filePath = path.join(ROOT_DIR, `${pageName}.html`);

    if (!fs.existsSync(filePath)) {
        return res.status(404).send(`'${pageName}.html' não encontrado.`);
    }

    res.sendFile(filePath);
});

app.listen(PORT, () => {
    console.log(`✅ Servidor rodando na porta ${PORT}`);
    console.log(`📄 HTMLs servidos da raiz`);
    console.log(`🖼️  Imagens:   /src/<nome>.png`);
    console.log(`🎬 Vídeo:      /Inicio.mp4`);
});