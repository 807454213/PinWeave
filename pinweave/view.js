"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const data = JSON.parse($("payload").textContent);
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = String(text);
    return n;
  };
  const svg = (tag, attrs, text) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, String(v)));
    if (text != null) node.textContent = text;
    return node;
  };
  const button = (text, fn, cls) => {
    const n = el("button", cls, text);
    n.type = "button";
    n.addEventListener("click", fn);
    return n;
  };
  const get = (dict, key) => Object.prototype.hasOwnProperty.call(dict, key) ? dict[key] : null;
  const stateText = {PASS:"通过", FAIL:"冲突", REVIEW:"待核"};
  const roleText = {supply:"供电",load:"受电",ground:"地",out:"输出",in:"输入",bus:"双向总线"};
  const issueText = {
    POWER_GND:"电源与地错接", DRIVE_CLASH:"输出冲突", NO_DRIVER:"缺少驱动",
    ROLE:"角色不符", SIGNAL:"信号不符", VOLTAGE:"电压越界", NO_RULE:"缺少声明",
    ANCHOR:"端点变化", NO_SIGNAL:"缺少通道", MISSING:"漏接", OPEN_PIN:"引脚开路",
    NO_PIN:"针号不存在", OCCUPIED:"重复占脚", NO_RANGE:"缺少电压范围",
    NO_PULLUP:"上拉待核", MULTI_PULLUP:"多重上拉", ISOLATED:"孤立端点", SHARED_NET:"多针同网"
  };
  const iconPath = {
    PASS:"M5.5 10.1 8.4 13 14.5 6.8",FAIL:"M7 7l6 6m0-6-6 6",REVIEW:"M10 5.5V11m0 3v.5"
  };
  function badge(state, text = stateText[state]) {
    const b = el("span", "state " + state);
    const icon = svg("svg",{viewBox:"0 0 20 20","aria-hidden":true});
    icon.append(svg("circle",{cx:10,cy:10,r:8.3}),svg("path",{d:iconPath[state]}));
    b.append(icon, text);
    return b;
  }
  function compact(s, limit=15) {
    let result = "", used = 0;
    for (const character of s) {
      const cells = character.codePointAt(0) > 255 ? 2 : 1;
      if (used + cells > limit) return Array.from(result).slice(0,-1).join("") + "…";
      used += cells;
      result += character;
    }
    return result;
  }
  const volts = r => r ? (r[0] === r[1] ? r[0] : r.join("–")) + " V" : "";
  const place = (port, pin) => port.ref + "." + pin;
  const contact = (port, n) => get(port.contacts, n);
  const net = (port, n) => contact(port,n)?.net || "—";
  const role = p => roleText[p?.rule?.role] || "未声明";
  const describe = (port,p) => place(port,p) + "  " + net(port,p);
  const count = data.cases.length;
  let index = 0, c, mode, result, selected, trialPins;
  const mobile = matchMedia("(max-width:620px)");

  function loadCase(i) {
    index = i;
    c = data.cases[index];
    mode = "original";
    result = c.result;
    selected = result.lines.findIndex(l => l.state !== "PASS");
    if (selected < 0) selected = result.lines.length ? 0 : -1;
    trialPins = c.wires.map(w => w.b);
    $("search").value = "";
    $("filter").checked = false;
    $("selector").value = String(index);
    Array.from($("cases").children).forEach((b,j) => b.setAttribute("aria-current",String(index === j)));
    $("title").textContent = c.title;
    $("digest").textContent = "ID " + c.fingerprint.slice(0, 12);
    $("sources").open = false;
    $("sourceText").replaceChildren();
    for (const side of ["a", "b"]) {
      const p = c[side];
      $("sourceText").append(el("p","",side.toUpperCase() + " 端  ·  " + p.title + "  /  "
        + p.source + "  /  " + p.ref + "  /  " + (p.part || "型号未记录") + "  /  接口约定 " + p.contract),
        el("code","",p.digest));
    }
    $("sourceText").append(el("p","","上方摘要取自全部元件的位号、针号及网络。电压范围和信号角色来自接口约定。未检查走线、连接器机械兼容性、逻辑门限、电流和信号完整性。"));
    if(c.delta) for (const side of ["a","b"]) {
      const p=c.delta.sources[side];
      $("sourceText").append(el("p","","对照版 "+side.toUpperCase()+" 端 · "+p.source+" / "+p.ref),
        el("code","",p.digest));
    }
    $("graphic").scrollTop = 0;
    drawChanges();
    render();
  }

  function drawChanges() {
    const delta=c.delta, body=$("changeBody");
    $("changes").hidden=!delta;
    body.replaceChildren();
    if(!delta) return;
    $("changes").open=delta.pins.length<=6;
    $("changeTitle").textContent="原始接线与「"+delta.title+"」对照 · "+delta.pins.length+
      " 个针位变化 · "+delta.wires.length+" 根线有变化";
    const reasons={endpoints:"同网端点变化",contract:"接口约定变化",rename:"网络改名",
      added:"新增针位",removed:"移除针位"};
    for(const p of delta.pins) {
      const row=el("div","change");
      row.append(el("code","",p.side.toUpperCase()+"."+p.pin),
        el("code","",(p.old?.net || "—")+" → "+(p.new?.net || "—")),
        el("span","",reasons[p.reason]));
      if(p.reason==="endpoints") row.append(el("span","",
        (p.old.peers.join(" · ")||"无")+" → "+(p.new.peers.join(" · ")||"无")));
      body.append(row);
    }
    if(delta.wires.length) {
      const links=el("div","change");
      links.append(el("span","","变化线路"));
      for(const w of delta.wires) {
        const text=w.id+"  "+(stateText[w.was.state]||"无")+" → "+(stateText[w.now.state]||"无");
        const i=c.wires.findIndex(line=>line.id===w.id);
        if(i<0) links.append(el("code","",text));
        else links.append(button(text,()=>{
          if(mode!=="original") setMode("original");
          selectLine(i,true);
        }));
      }
      body.append(links);
    }
  }

  function trialResult() {
    const lines = c.wires.map((w,i) => ({...w,b:trialPins[i],...c.matrix[w.a][trialPins[i]]}));
    const counts = {PASS:0,FAIL:0,REVIEW:0};
    lines.forEach(l => counts[l.state]++);
    return {lines, counts, unwired:[], state:counts.FAIL ? "FAIL" : counts.REVIEW ? "REVIEW" : "PASS"};
  }
  const views = {original:"原始接线",candidate:"换线复验",alternative:"备选复验",trial:"手动试接"};
  function setMode(next) {
    mode = next;
    if (mode === "original") result = c.result;
    else if (mode === "trial") result = trialResult();
    else result = c.plan[mode].recheck;
    $("filter").checked = false;
    $("search").value = "";
    render();
    $("viewSwitcher").querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
  }
  function drawSwitch() {
    const list = ["original"];
    if (c.plan.candidate) list.push("candidate");
    if (c.plan.alternative) list.push("alternative");
    if (Object.keys(c.matrix).length && c.wires.filter(w=>!w.locked).length >= 2) list.push("trial");
    $("viewSwitcher").hidden = list.length === 1;
    $("viewSwitcher").replaceChildren(...list.map(key => {
      const b = button(views[key], () => setMode(key));
      b.setAttribute("aria-pressed",String(mode === key));
      return b;
    }));
    const container = $("trial");
    container.hidden = mode !== "trial";
    if (container.hidden) return;
    const options = c.wires.map((w,i)=>({w,i})).filter(e=>!e.w.locked);
    const select = (title, initial) => {
      const s = el("select");
      s.setAttribute("aria-label",title);
      for (const {w,i} of options) s.add(new Option(w.id + " · B." + trialPins[i],String(i)));
      s.selectedIndex = initial;
      return s;
    };
    let first = options.findIndex(p=>p.i === selected);
    if (first < 0) first = 0;
    const left = select("第一根试接线", first);
    const right = select("第二根试接线", (first+1)%options.length);
    const swap = button("互换 B 端",()=>{
      const i = Number(left.value), j = Number(right.value);
      [trialPins[i],trialPins[j]] = [trialPins[j],trialPins[i]];
      selected = i;
      setMode("trial");
    },"primary");
    const update = () => { swap.disabled = left.value === right.value; };
    left.addEventListener("change",update);
    right.addEventListener("change",update);
    const reset = button("复原",()=>{ trialPins=c.wires.map(w=>w.b);setMode("trial"); },"secondary");
    container.replaceChildren(left, right, swap, reset);
  }
  function summary() {
    $("summary").replaceChildren();
    const x = result.counts;
    const status = result.state === "PASS" ? "全部通过" : result.state === "REVIEW" ? "待核实" :
      result.unwired.length ? "接线异常" : "存在冲突";
    const parts = [x.PASS+" 根通过",x.FAIL+" 根冲突",x.REVIEW+" 根待核"];
    if (result.unwired.length) parts.push(result.unwired.length+" 个针位未接");
    $("summary").append(badge(result.state,status),el("span","details",parts.join("  ·  ")));
    $("filterWrap").hidden = result.state === "PASS" || x.PASS === 0;
    $("wiringLabel").textContent = views[mode] + "  /  " + result.lines.length + " 根线";
    $("caption").textContent = views[mode];
  }
  function selectLine(i, scroll=false, keyboard=false) {
    selected = i;
    drawGraphic();
    drawEvidence();
    drawTable();
    const chosen = $("graphic").querySelector(".active[data-index]");
    if(scroll) (chosen || $("diagramTitle")).scrollIntoView({block:"center"});
    if(keyboard) chosen?.focus({preventScroll:true});
  }

  function drawGraphic() {
    const area = $("graphic");
    const boards = el("div","boards");
    for (const key of ["a","b"]) {
      const p = c[key];
      const title = el("div","board");
      title.append(el("code","",key.toUpperCase()+"  "),p.title,
        el("small","",p.ref+"  ·  "+(p.part || p.id)));
      boards.append(title);
    }
    const scrollTop = area.scrollTop, scrollLeft = area.scrollLeft;
    const width = Math.max(mobile.matches ? 306 : 440, area.clientWidth - (mobile.matches?22:42));
    const narrow = width < 495;
    const row = narrow?54:51, pad = 9;
    const left = Object.keys(c.a.contacts), right = Object.keys(c.b.contacts);
    for (const wire of result.lines) {
      if (!left.includes(wire.a)) left.push(wire.a);
      if (!right.includes(wire.b)) right.push(wire.b);
    }
    const height = Math.max(left.length,right.length) * row + 2*pad;
    const edge = narrow ? 6:14;
    const box = Math.min(230,Math.round(width * (narrow ? 0.321 : 0.295)));
    const start = edge + box, finish = width-start;
    const gap = finish-start;
    const sy = (which, num) => pad + (which.indexOf(num)+.5)*row;
    const chart = svg("svg",{viewBox:[0,0,width,height].join(" "),class:"wiring",
      role:"group","aria-label":"连接器 A 与 B 的实际针号和线序"});
    const yA = p=>sy(left,p), yB=p=>sy(right,p);
    const emphasized = $("filter").checked;
    function term(parent, side, pin, y) {
      const isA = side==="a", x = isA?edge:finish, p = contact(c[side],pin);
      const numSize = narrow?24:33;
      const boxStart = isA ? x+box-numSize-4 : x+4;
      const top = y - (row-6)/2;
      const textX = isA ? x+(narrow?5:10) : x+box-(narrow?5:10);
      const align = isA?"start":"end";
      const limit = Math.max(5,Math.floor((box-numSize-16)/(narrow?6.8:8)));
      const netName = p ? (p.net || "未连网") : "无此针";
      const g=svg("g",{});
      g.append(svg("title",{},describe(c[side],pin)+" · "+role(p)));
      g.append(svg("rect",{x,y:top,width:box,height:row-6,rx:6,class:"terminal"}));
      g.append(svg("rect",{x:boxStart,y:y-15,width:numSize,height:30,rx:4,class:"pin"}));
      g.append(svg("text",{x:boxStart+numSize/2,y:y+4.5,class:"pinlabel","text-anchor":"middle",
        style:"font-size:"+(pin.length>3?10:13)+"px"},compact(pin,narrow?3:4)));
      g.append(svg("text",{x:textX,y:y-3,"text-anchor":align,style:"font-size:"+(narrow?11.5:13)+"px"},
        compact(netName,limit)));
      const lab = p?.rule?.drive || p?.rule?.accept;
      const sub = role(p) + (!narrow && box>164 && lab ? "  "+volts(lab) : "");
      g.append(svg("text",{x:textX,y:y+13,"text-anchor":align,class:"role"},
        compact(sub,Math.floor((box-numSize-14)/6.4))));
      parent.append(g);
    }
    const indexes = result.lines.map((_,i)=>i);
    for (const i of indexes) {
      const line = result.lines[i], active=i===selected;
      const y=yA(line.a), z=yB(line.b);
      const text = line.id+"  "+describe(c.a,line.a)+" 到 "+describe(c.b,line.b)+"，"+stateText[line.state];
      const group = svg("g",{
        class:[line.state, active?"active":"", line.state!=="PASS"?"bad":"",
          emphasized && line.state==="PASS" && !active ? "dim":""].join(" "),
        "data-index":i,role:"button",tabindex:0,"aria-label":text,"aria-pressed":String(active)
      });
      group.append(svg("title",{},text));
      group.addEventListener("click",()=>selectLine(i));
      group.addEventListener("keydown",e=>{
        if (["Enter"," "].includes(e.key)) {e.preventDefault();selectLine(i,false,true);}
        if (["ArrowUp","ArrowDown"].includes(e.key)) {
          e.preventDefault();
          const offset = e.key === "ArrowUp" ? -1 : 1;
          selectLine((i + offset + indexes.length) % indexes.length,true,true);
        }
      });
      const a = start+gap*.34, b = finish-gap*.34;
      const path = "M"+start+" "+y+"H"+a+" C"+(a+gap*.16)+" "+y+" "+(b-gap*.16)+" "+z+" "+b+" "+z+"H"+finish;
      group.append(svg("path",{d:path,stroke:"#fbfdfd","stroke-width":7,fill:"none"}));
      group.append(svg("path",{d:path,class:"link"}),svg("path",{d:path,class:"hit"}));
      term(group,"a",line.a,y);
      term(group,"b",line.b,z);
      for (const [cx,cy] of [[start,y],[finish,z]]) {
        group.append(svg("circle",{cx,cy,r:active?4:3,fill:"currentColor"}));
      }
      const tx = y===z ? width/2:start+gap*.205;
      const tagWidth = Math.min(gap * (y===z ? 0.85 : 0.38),narrow?48:78,
        (narrow?7:7.8)*line.id.length+(narrow?14:33));
      const top = y-11.5;
      group.append(svg("rect",{x:tx-tagWidth/2,y:top,width:tagWidth,height:23,rx:5,class:"tagbox"}));
      const showIcon = tagWidth>=53;
      if(showIcon) {
        const d = line.state==="PASS" ? "M-4 0 -1 3 4-3" :
          line.state==="REVIEW" ? "M0-4V0M0 3v1":"M-3-3 3 3M-3 3 3-3";
        group.append(svg("path",{d,transform:"translate("+(tx-tagWidth/2+12)+" "+y+")",
          "stroke-width":1.8,stroke:active?"#fff":"currentColor",fill:"none","stroke-linecap":"round"}));
      }
      group.append(svg("text",{x:tx+(showIcon?7:0),y:y+4,"text-anchor":"middle",class:"wireid",
        style:"font-size:"+(tagWidth<40?10.5:12)+"px"},
        compact(line.id,Math.max(2,Math.floor((tagWidth-(showIcon?22:6))/7)))));
      chart.append(group);
    }
    for (const issue of result.unwired) {
      const g=svg("g",{class:"FAIL active"});
      term(g,issue.side,issue.pin,issue.side==="a"?yA(issue.pin):yB(issue.pin));
      const isA=issue.side==="a";
      g.append(svg("text",{x:(isA?start+7:finish-7),y:(isA?yA(issue.pin):yB(issue.pin))+4,
        "text-anchor":isA?"start":"end",style:"font-size:11px;fill:currentColor"},"未接"));
      chart.append(g);
    }
    area.replaceChildren(boards,chart);
    area.scrollTop=scrollTop;area.scrollLeft=scrollLeft;
    $("hint").textContent = mode==="trial" ? "试接按原始资料即时复核，不改写文件。锁定线不可互换。" :
      result.unwired.length ? result.unwired.map(p=>p.text).join("。") :
      "选择线路查看依据，可用上下键切换。数字为实际针号，虚线表示冲突或待核。";
  }

  function drawEvidence() {
    const aside=$("evidence"), w=result.lines[selected];
    aside.replaceChildren();
    if(!w) {
      aside.append(el("h2","","没有接线记录"),el("p","issuecopy","请在配置文件中补充线号及两端实际针号。"));
      return;
    }
    const head=el("div","ev-name"), major=w.issues.find(i=>i.state===w.state);
    head.append(el("code","",w.id+(w.locked?" · 已锁定":"")),
      badge(w.state,major ? issueText[major.code] || stateText[w.state] : "连接相容"));
    aside.append(head);
    if(!w.issues.length) aside.append(el("p","issuecopy","两端网络与声明的接口约束相符。"));
    for(const issue of w.issues) aside.append(el("p","issuecopy "+issue.state,issue.text+"。"));
    function kv(parent,name,value) {
      const p=el("p");
      p.append(el("span","",name),value);
      parent.append(p);
    }
    for (const side of ["a","b"]) {
      const port=c[side], pin=w[side], p=contact(port,pin), r=p?.rule || {};
      const end=el("div","endpoint");
      const title=el("h3");
      title.append(el("span","",side.toUpperCase()+" 端 · "+place(port,pin)),
        el("code","",p?.net || "未连接"));
      end.append(title);
      kv(end,"用途",role(p)+(r.signal?"  /  "+r.signal:""));
      if(r.drive) kv(end,r.role==="bus"?"上拉":"提供",volts(r.drive));
      if(r.accept) kv(end,"允许",volts(r.accept));
      kv(end,"同网",p?.peers.join("  ·  ") || "无同网端点");
      aside.append(end);
    }
    if(c.delta) {
      const old=el("div","old");
      old.append(el("strong","","对照 · "+c.delta.title));
      const changes=c.delta.pins.filter(d=>d.pin===w[d.side]);
      for(const d of changes) {
        kv(old,d.side.toUpperCase()+"."+d.pin,(d.old?.net||"—")+" → "+(d.new?.net||"—"));
        if(d.old?.net===d.new?.net) old.append(el("p","",d.reason==="contract"?"接口声明有变":"同网端点有变"));
      }
      const transition=c.delta.wires.find(item=>item.id===w.id);
      if(transition?.was?.b && transition.was.b!==w.b) kv(old,"线束 B 端",transition.was.b+" → "+w.b);
      if(!changes.length && old.children.length===1) old.append(el("p","","该针位的网表及约定未变。"));
      aside.append(old);
    }
  }

  function drawPlan() {
    const target=$("solution"), plan=c.plan;
    const isOrig=mode==="original";
    const title={topology:"先核对线束",unchanged:"无需换位",impossible:"仅换线无法解决",
      review:"需人工核实",unique:"建议换位",ambiguous:"存在同优接法"};
    const text=el("div"), head=el("div","planhead");
    const h=isOrig?title[plan.kind]:mode==="trial"?"试接结果":"候选复验";
    head.append(el("h2","",h));
    let detail=plan.note;
    if(mode==="trial") {
      const count=c.wires.filter((w,i)=>w.b!==trialPins[i]).length;
      detail="与原始接线相比，B 端有 "+count+" 根线改动。"+(result.state==="PASS"?"当前接法满足声明约束。":"请根据图中提示复核。");
    } else if(plan.candidate) {
      const choice=mode==="alternative"?plan.alternative:plan.candidate;
      const moves=el("div","moves");
      for (const m of choice.moves) moves.append(el("code","",m.id+"  B."+m.from+" → B."+m.to));
      head.append(moves);
      if(!isOrig) detail="候选的 "+result.lines.length+" 根线已全部通过。原始接线记录保持不变。";
    }
    text.append(head,el("p","",detail));
    target.className="solution"+(isOrig && ["impossible","topology"].includes(plan.kind)?" risk":
        (result.state==="REVIEW"?" review":""));
    target.replaceChildren(text);
    if(isOrig && plan.candidate) target.append(button("查看换线复验",()=>setMode("candidate"),"primary"));
    else if(!isOrig) target.append(button("返回原始接线",()=>setMode("original"),"secondary"));
  }

  function drawTable() {
    const query=$("search").value.trim().toLowerCase();
    const table=$("table");
    table.replaceChildren();
    result.lines.forEach((w,i)=>{
      const terms=[w.id,w.state,stateText[w.state],...w.issues.map(x=>x.text+" "+x.code)];
      for(const s of ["a","b"]) terms.push(describe(c[s],w[s]),...(contact(c[s],w[s])?.peers || []));
      if(query && !terms.join(" ").toLowerCase().includes(query)) return;
      const row=el("tr",i===selected?"selected":"");
      const id=el("td");
      const choose=button(w.id,()=>selectLine(i,true));
      choose.setAttribute("aria-label","定位 "+w.id);
      id.append(choose);
      row.append(id);
      for(const s of ["a","b"]) row.append(el("td","num",place(c[s],w[s])),el("td","num",net(c[s],w[s])));
      const verdict=el("td");
      verdict.append(badge(w.state));
      const explanation=w.issues.length ? w.issues.map(v=>v.text).join(" / ") : "接口约束相符";
      row.append(verdict,el("td","",explanation+(w.locked?" · 已锁定":"")));
      table.append(row);
    });
    for(const error of result.unwired) {
      const side=error.side;
      if(query && !(error.text+" "+net(c[side],error.pin)).toLowerCase().includes(query))continue;
      const row=el("tr");
      row.append(el("td","","未接"));
      for(const s of ["a","b"]) row.append(el("td","num",s===side?place(c[s],error.pin):"—"),
        el("td","num",s===side?net(c[s],error.pin):"—"));
      const mark=el("td");mark.append(badge("FAIL"));
      row.append(mark,el("td","",error.text));table.append(row);
    }
    $("empty").hidden = table.children.length > 0;
    $("empty").textContent="没有匹配的线号、网络或端点，请更换关键词。";
  }

  function exportCSV() {
    const rows=[["案例","接线版本","案例结论","线号","A 端","A 网络","B 端","B 网络","锁定","单线结论","依据"]];
    const start=[c.id,views[mode],result.state];
    for(const l of result.lines) rows.push([...start,l.id,place(c.a,l.a),net(c.a,l.a),place(c.b,l.b),
      net(c.b,l.b),l.locked?"是":"否",l.state,l.issues.map(i=>i.text).join(" / ")]);
    for(const e of result.unwired) {
      const row=[...start,"","","","","","","FAIL",e.text];
      const pos=e.side==="a"?4:6;
      row[pos]=place(c[e.side],e.pin);row[pos+1]=net(c[e.side],e.pin);rows.push(row);
    }
    const quote=x=>{
      let s=String(x);
      if(/^\s*[=+@＝＋＠－-]/.test(s)) s="'"+s;
      return '"'+s.replaceAll('"','""')+'"';
    };
    const csv="\ufeff"+rows.map(r=>r.map(quote).join(",")).join("\r\n");
    const link=el("a");
    link.href=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
    link.download="PinWeave-"+(index+1)+"-"+mode+".csv";
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  }
  function render() {
    summary();drawSwitch();drawEvidence();drawGraphic();drawPlan();drawTable();
  }
  $("caseCount").textContent=String(count).padStart(2,"0");
  $("project").textContent=data.title;
  document.title=data.title+" · 线序镜";
  data.cases.forEach((item,i)=>{
    const btn=button("",()=>loadCase(i));
    const icon=badge(item.result.state,"");
    btn.setAttribute("aria-label",item.title+"，"+stateText[item.result.state]);
    btn.append(icon,el("span","",item.title));
    $("cases").append(btn);
    $("selector").add(new Option(item.title+" · "+stateText[item.result.state],String(i)));
  });
  $("selector").addEventListener("change",e=>loadCase(Number(e.target.value)));
  $("filter").addEventListener("change",drawGraphic);
  $("export").addEventListener("click",exportCSV);
  $("print").addEventListener("click",()=>window.print());
  $("search").addEventListener("input",drawTable);
  loadCase(0);
  let width=$("graphic").clientWidth;
  new ResizeObserver(()=>{
    const now=$("graphic").clientWidth;
    if(width!==now) {width=now;drawGraphic();}
  }).observe($("graphic"));
})();
