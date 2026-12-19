// Read-only body for "lceda-pro invoke". Arguments are data, never JS source.
const { names } = __CLI__.args;
const project = await eda.dmt_Project.getCurrentProjectInfo();
const boot = { state: "booting" };
if (!project?.uuid) return boot;
if (!await eda.dmt_Project.waitForReady(project.uuid, 20000)) return boot;
const schematics = await eda.dmt_Schematic.getAllSchematicsInfo();
if (!schematics?.length) return boot;
const version = eda.sys_Environment.getEditorCurrentVersion();
const available = schematics.map(s => s.name);
if (!names.length) return { state: "ready", version, available, results: [] };
const results = [];
for (const name of names) {
    const matches = schematics.filter(s => s.name === name);
    if (matches.length !== 1 || !matches[0].page?.[0]) {
        throw Error("请指定唯一的原理图名。可用项 " + available.join(", "));
    }
    const target = matches[0];
    const tab = await eda.dmt_EditorControl.openDocument(target.page[0].uuid);
    if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab, 30000)) {
        throw Error("图页未就绪 " + name);
    }
    const settle = async () => {
        const state = await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });
        if (!state?.ok) throw Error("图页尚未同步 " + name);
        const active = await eda.dmt_Schematic.getCurrentSchematicInfo();
        if (active?.uuid !== target.uuid) throw Error("当前原理图与目标不符 " + name);
    };
    const read = async () => {
        await settle();
        const f = await eda.sch_ManufactureData.getNetlistFile("PinWeave", "JLCEDA");
        if (!f?.size) throw Error("网表为空 " + name);
        return await f.text();
    };
    // Reject unstable exports, even after the documented barrier has completed.
    const first = await read();
    const second = await read();
    await settle();
    results.push({ name, first, second });
}
return { state: "ready", version, available, results };
