"""Local browser playground for editing and running Ponk programs."""

from __future__ import annotations

import json
import ipaddress
import os
import re
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

MAX_SOURCE_BYTES = 64 * 1024
MAX_REQUEST_BYTES = 256 * 1024
MAX_PROJECT_FILES = 50
PLAYGROUND_TIMEOUT_SECONDS = 3
MAX_OUTPUT_BYTES = 1024 * 1024
MAX_DEBUG_STEPS = 250
MAX_DEBUG_VARIABLES = 24

_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Ponk Studio</title>
  <style>
    :root { color-scheme: dark; font: 14px/1.5 system-ui, sans-serif; background: #0a0f1b; color: #e7eaf3; --surface:#111827; --surface-raised:#151e30; --line:#28344a; --muted:#99a6bc; --accent:#a994ff; }
    * { box-sizing: border-box; }
    body { margin: 0; min-width: 320px; min-height: 100vh; }
    button, select { border: 1px solid #344158; border-radius: 8px; background: #182235; color: #e7eaf3; padding: 7px 11px; font: inherit; cursor: pointer; transition: background .15s, border-color .15s, transform .15s; }
    button:hover:not(:disabled) { border-color: #7885a5; background: #222e45; }
    button:disabled { opacity: .55; cursor: not-allowed; }
    button:focus-visible, select:focus-visible, input:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
    .topbar { position:sticky; top:0; z-index:5; height:62px; display:flex; align-items:center; gap:14px; padding:0 22px; border-bottom:1px solid #283249; background:#0e1625ee; backdrop-filter:blur(16px); }
    .brand { display:flex; align-items:center; gap:10px; margin:0; font-size:17px; letter-spacing:.01em; }
    .brand-mark { display:grid; place-items:center; width:31px; height:31px; border-radius:10px; background:linear-gradient(145deg,#c3b4ff,#8e77ed); color:#171329; font-weight:900; box-shadow:0 4px 18px #9b84ff33; }
    .local-badge { border:1px solid #285844; border-radius:99px; padding:3px 9px; color:#84e2b2; font-size:11px; }
    .top-hint { margin-left:auto; color:#98a3ba; font-size:12px; }
    .workspace { display:grid; grid-template-columns:258px minmax(0,1fr); min-height:calc(100vh - 62px); }
    .sidebar { display:flex; flex-direction:column; min-height:0; padding:17px 12px; border-right:1px solid #232c40; background:#0d1421; }
    .project-switcher { display:grid; gap:8px; padding:0 3px 18px; }
    .section-label { color:#929db5; font-size:10px; font-weight:750; letter-spacing:.13em; }
    .project-select-row { display:flex; gap:6px; }
    #project-select { width:100%; min-width:0; text-overflow:ellipsis; }
    .project-actions { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:5px; }
    .project-actions button, .file-actions button { padding:6px 7px; font-size:11px; }
    .project-heading { display:flex; align-items:center; justify-content:space-between; gap:5px; padding:0 3px 9px; color:#929db5; font-size:10px; font-weight:750; letter-spacing:.12em; }
    .file-actions { display:flex; gap:4px; }
    .file-actions #new-file { width:29px; padding:0; font-size:17px; line-height:1; }
    #file-list { display:grid; align-content:start; gap:4px; overflow-y:auto; }
    .file-item { width:100%; border-color:transparent; background:transparent; text-align:left; font-family:ui-monospace,monospace; font-size:12px; }
    .file-item.active { border-color:#514783; background:#272342; color:#d3c8ff; }
    .sidebar-hint { margin:auto 7px 0; padding-top:18px; color:#8591aa; font-size:11px; line-height:1.7; }
    .main { min-width:0; min-height:0; display:flex; flex-direction:column; padding:18px clamp(14px,2.2vw,30px) 20px; gap:12px; }
    .filebar, .runbar, .console-heading { display: flex; align-items: center; gap: 8px; }
    .runbar { flex-wrap:wrap; }
    .filename { overflow: hidden; margin-right: auto; font: 14px ui-monospace, monospace; text-overflow: ellipsis; white-space: nowrap; }
    .editor-layout { flex:0 0 clamp(340px,52vh,690px); min-height:0; display:grid; grid-template-columns:minmax(0,1fr) minmax(245px,290px); gap:12px; }
    #source { width:100%; height:100%; min-height:200px; padding:19px; border:1px solid #303a53; border-radius:11px; outline:none; background:#0f1726; color:#eef0ff; font:14px/1.78 ui-monospace,SFMono-Regular,monospace; tab-size:4; resize:vertical; box-shadow:0 10px 32px #00000014; }
    #source:focus { border-color:#9985f5; box-shadow:0 0 0 1px #9985f533,0 12px 36px #0002; }
    .helper-card { min-width:0; overflow:auto; padding:16px; border:1px solid #28354c; border-radius:11px; background:linear-gradient(160deg,#141f32,#111827 72%); }
    .helper-card h2 { margin:0 0 5px; font-size:14px; }
    .helper-subtitle { margin:0 0 13px; color:#929db5; font-size:11px; }
    .helper-status { display:flex; align-items:center; gap:7px; margin:0 0 10px; font-size:12px; font-weight:650; }
    .status-dot { width:8px; height:8px; border-radius:50%; background:#8792a8; }
    .helper-status.good .status-dot { background:#45d39a; }
    .helper-status.bad .status-dot { background:#ff7676; }
    #helper-diagnostics { max-height:130px; min-height:55px; border:0; padding:0; background:transparent; color:#c6cede; font:11px/1.6 ui-monospace, monospace; }
    .helper-tips { margin:12px 0 0; padding:11px 0 0 16px; border-top:1px solid #273149; color:#98a3ba; font-size:11px; line-height:1.75; }
    .guide { margin-top:17px; padding-top:13px; border-top:1px solid #273149; }
    .guide h3 { margin:0 0 9px; color:#dce1ef; font-size:12px; }
    .guide details { padding:8px 0; border-top:1px solid #202b3e; }
    .guide summary { color:#c6cede; font-size:11px; font-weight:650; cursor:pointer; }
    .guide p, .guide li { color:#98a3ba; font-size:11px; line-height:1.65; }
    .guide p { margin:7px 0 0; }
    .guide code { color:#d5caff; font:10px ui-monospace,monospace; }
    .run-button { border-color:#a78bfa; background:linear-gradient(135deg,#b4a1ff,#957cf2); color:#171329; font-weight:750; box-shadow:0 4px 15px #8f76ef25; }
    .run-button:hover:not(:disabled) { border-color:#c1afff; background:#c1afff; }
    .hint { color: #aab1c2; font-size: 13px; }
    .error { color: #ff9a9a; } .success { color: #88e0ad; }
    .console-area { display:grid; grid-template-columns:1fr 1fr; gap:10px; min-height:180px; }
    .console-column { display:grid; grid-template-rows:auto auto minmax(90px, 1fr); gap:5px; min-width:0; min-height:0; }
    .console-heading h2 { margin: 0 auto 0 0; font-size: 14px; }
    .console-heading button { padding: 5px 9px; font-size:12px; }
    .console-label { margin: 0 0 5px; color: #99a5bc; font-size: 10px; font-weight: 750; letter-spacing:.08em; text-transform:uppercase; }
    pre { min-height: 0; max-height:none; margin: 0; padding: 11px; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; border: 1px solid #2b354b; border-radius: 8px; background: #101729; font:12px/1.6 ui-monospace, monospace; }
    .preview-panel { display: grid; gap: 8px; }
    .preview-panel[hidden], .debugger[hidden], .console-area[hidden] { display:none; }
    .panel-heading { display:flex; align-items:center; justify-content:space-between; gap:10px; }
    .panel-heading .console-label { margin:0; }
    .preview-frame { width:100%; min-height:320px; border:1px solid #394154; border-radius:10px; background:white; box-shadow:0 10px 28px #0003; }
    .debugger { display: grid; gap: 8px; padding:9px 11px; border:1px solid #28334a; border-radius:8px; background:#111a2d; }
    .debugger-controls { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    #debug-position { margin-right: auto; color: #aab1c2; font: 11px ui-monospace, monospace; }
    #debug-variables { max-height: 90px; }
    @media (max-width: 1000px) { .workspace { grid-template-columns:220px minmax(0,1fr); } .editor-layout { grid-template-columns:minmax(0,1fr) 245px; } }
    @media (max-width: 720px) {
      .topbar { height:56px; padding:0 13px; gap:9px; }
      .workspace { grid-template-columns:1fr; min-height:calc(100vh - 56px); }
      .sidebar { border-right:0; border-bottom:1px solid #293143; }
      #file-list { display: flex; overflow-x: auto; }
      .file-item { width: auto; flex: 0 0 auto; }
      .sidebar-hint { display: none; }
      .main { padding: 12px; }
      .top-hint { display: none; }
      .editor-layout { flex-basis:auto; grid-template-columns:1fr; grid-template-rows:minmax(280px,52vh) auto; }
      .helper-card { max-height:220px; }
      .console-area { grid-template-columns:1fr; }
      .console-area { min-height:0; }
      .console-column { min-height:140px; }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <h1 class="brand"><span class="brand-mark" aria-hidden="true">P</span>Ponk Studio</h1>
    <span class="local-badge">Local workspace</span>
    <span id="save-status" class="hint" role="status">Saved in this browser</span>
    <span class="top-hint">Ctrl+Enter / Cmd+Enter to run project</span>
  </header>
  <div class="workspace">
    <aside class="sidebar" aria-label="Project files">
      <section class="project-switcher" aria-label="Project manager">
        <label class="section-label" for="project-select">PROJECT</label>
        <div class="project-select-row">
          <select id="project-select" aria-label="Current project"></select>
          <button id="new-project" type="button" aria-label="New project" title="New project">+</button>
        </div>
        <div class="project-actions">
          <button id="rename-project" type="button">Rename</button>
          <button id="import-project" type="button">Import</button>
          <button id="export-project" type="button">Export</button>
          <button id="delete-project" type="button">Delete</button>
        </div>
      </section>
      <div class="project-heading">
        <span>FILES</span>
        <div class="file-actions">
          <button id="import-files" type="button" title="Import .ponk files">Import files</button>
          <button id="new-file" type="button" aria-label="New file" title="New file">+</button>
        </div>
      </div>
      <nav id="file-list" aria-label="Files"></nav>
      <input id="file-picker" type="file" accept=".ponk" multiple hidden>
      <input id="project-picker" type="file" accept=".ponkproj.json,application/json" hidden>
      <p class="sidebar-hint">Projects are saved in this browser. Import `.ponk` files to build a multi-file project, then export a portable project backup.</p>
    </aside>
    <main class="main">
      <div class="filebar">
        <span id="active-name" class="filename"></span>
        <button id="rename-file" type="button">Rename</button>
        <button id="delete-file" type="button">Delete</button>
      </div>
      <div class="editor-layout">
        <textarea id="source" spellcheck="false" aria-label="Ponk source code" aria-describedby="helper-description"></textarea>
        <aside class="helper-card" aria-label="Live code helper">
          <h2>Quick guide &amp; live helper</h2>
          <p id="helper-description" class="helper-subtitle">Checking your project as you type. All checks run locally.</p>
          <p id="helper-status" class="helper-status"><span class="status-dot"></span><span>Waiting for code</span></p>
          <pre id="helper-diagnostics" aria-live="polite">Start typing to check syntax and names.</pre>
          <ul class="helper-tips">
            <li>Write instructions as readable English.</li>
            <li>Indent lines inside If, Repeat, While, and To blocks.</li>
            <li>Start a comment with <code>***</code>.</li>
          </ul>
          <section class="guide" aria-label="Ponk quick guide">
            <h3>Getting started</h3>
            <details open>
              <summary>Write a first program</summary>
              <p><code>Let score be 0</code><br><code>Add 1 to score</code><br><code>Show "Score: {score}"</code></p>
            </details>
            <details>
              <summary>Use multiple files</summary>
              <p>Use <code>Import files</code> to add existing `.ponk` files, or use <code>+</code> to create one. Add <code>Use helpers</code> in your main file to use functions from <code>helpers.ponk</code>.</p>
            </details>
            <details>
              <summary>Run or preview</summary>
              <p><b>Run program</b> runs all project files and shows console output. <b>Preview website</b> previews only the file open in the editor; changing files clears that preview.</p>
            </details>
            <details>
              <summary>Debug and save</summary>
              <p><b>Debug</b> records steps for the whole project. Projects save in this browser. Export a project to back it up or move it to another browser.</p>
            </details>
          </section>
        </aside>
      </div>
      <div class="runbar">
        <button id="run" class="run-button" type="button">Run program</button>
        <button id="preview-site" type="button" title="Preview only the file open in the editor">Preview website</button>
        <button id="debug" type="button">Debug</button>
        <button id="toggle-preview" type="button" aria-controls="preview-panel" aria-expanded="false" disabled>Show preview</button>
        <button id="toggle-debugger" type="button" aria-controls="debugger-panel" aria-expanded="true">Hide debugger</button>
        <button id="toggle-console" type="button" aria-controls="console-panel" aria-expanded="true">Hide console</button>
        <span id="status" class="hint" role="status">Ready</span>
      </div>
      <section id="preview-panel" class="preview-panel" hidden>
        <p class="console-label">Website / game preview</p>
        <iframe id="preview-frame" class="preview-frame" title="Ponk website preview" sandbox="allow-scripts"></iframe>
      </section>
      <section id="debugger-panel" class="debugger" aria-label="Ponk debugger">
        <div class="debugger-controls">
          <strong>Debugger</strong>
          <button id="debug-back" type="button" disabled>Back</button>
          <button id="debug-step" type="button" disabled>Step</button>
          <button id="debug-continue" type="button" disabled>Continue</button>
          <span id="debug-position" role="status">Run Debug to record steps</span>
        </div>
        <pre id="debug-variables" aria-label="Variables">Variables will appear here when debugging.</pre>
      </section>
      <section id="console-panel" class="console-area" aria-label="Program console">
        <div class="console-column">
          <div class="console-heading">
            <h2>Console</h2>
            <button id="copy" type="button">Copy output</button>
            <button id="clear" type="button">Clear</button>
          </div>
          <p id="output-label" class="console-label">Program output</p>
          <pre id="output" aria-live="polite">Run your project to see its output.</pre>
        </div>
        <div class="console-column">
          <p class="console-label">Compiler and runtime messages</p>
          <pre id="diagnostics" aria-live="polite">Errors and warnings will appear here.</pre>
        </div>
      </section>
    </main>
  </div>
  <script>
    const source = document.querySelector("#source");
    const output = document.querySelector("#output");
    const outputLabel = document.querySelector("#output-label");
    const diagnostics = document.querySelector("#diagnostics");
    const helperDiagnostics = document.querySelector("#helper-diagnostics");
    const helperStatus = document.querySelector("#helper-status");
    const status = document.querySelector("#status");
    const saveStatus = document.querySelector("#save-status");
    const button = document.querySelector("#run");
    const previewButton = document.querySelector("#preview-site");
    const previewPanel = document.querySelector("#preview-panel");
    const previewFrame = document.querySelector("#preview-frame");
    const previewToggle = document.querySelector("#toggle-preview");
    const debuggerPanel = document.querySelector("#debugger-panel");
    const debuggerToggle = document.querySelector("#toggle-debugger");
    const consolePanel = document.querySelector("#console-panel");
    const consoleToggle = document.querySelector("#toggle-console");
    const debugButton = document.querySelector("#debug");
    const debugBackButton = document.querySelector("#debug-back");
    const debugStepButton = document.querySelector("#debug-step");
    const debugContinueButton = document.querySelector("#debug-continue");
    const debugPosition = document.querySelector("#debug-position");
    const debugVariables = document.querySelector("#debug-variables");
    const copyButton = document.querySelector("#copy");
    const clearButton = document.querySelector("#clear");
    const fileList = document.querySelector("#file-list");
    const activeName = document.querySelector("#active-name");
    const renameButton = document.querySelector("#rename-file");
    const deleteButton = document.querySelector("#delete-file");
    const projectSelect = document.querySelector("#project-select");
    const newProjectButton = document.querySelector("#new-project");
    const renameProjectButton = document.querySelector("#rename-project");
    const importProjectButton = document.querySelector("#import-project");
    const exportProjectButton = document.querySelector("#export-project");
    const deleteProjectButton = document.querySelector("#delete-project");
    const importFilesButton = document.querySelector("#import-files");
    const filePicker = document.querySelector("#file-picker");
    const projectPicker = document.querySelector("#project-picker");
    let debugSteps = [];
    let debugIndex = -1;
    let checkTimer = null;
    let checkSequence = 0;
    let previewSequence = 0;
    const storageKey = "ponk.studio.projects.v1";
    const legacyStorageKey = "ponk.studio.workspace.v1";
    const maxProjectFiles = 50;
    const maxProjectBytes = 64 * 1024;
    const maxProjectNameLength = 40;
    const defaultFiles = {
      "main.ponk": `Show "My first Ponk website"
Show "Change this text and choose Preview website to see it here."`
    };
    const validFilename = name => /^[A-Za-z0-9][A-Za-z0-9 _-]{0,55}\\.ponk$/i.test(name);
    const validProjectName = name => /^[A-Za-z0-9][A-Za-z0-9 _-]{0,39}$/.test(name);
    const migrateFilename = name => name.replace(/\\.plain$/i, ".ponk");
    const cloneDefaultFiles = () => JSON.parse(JSON.stringify(defaultFiles));
    let projects = {
      "My first project": { files: cloneDefaultFiles(), activeFile: "main.ponk" }
    };
    let activeProject = "My first project";
    let files = projects[activeProject].files;
    let activeFile = "main.ponk";
    let outputsByFile = {};
    let migratedWorkspace = false;

    function validateProjectFiles(value) {
      if (!value || typeof value !== "object" || Array.isArray(value) ||
          Object.keys(value).length === 0 || Object.keys(value).length > maxProjectFiles) {
        throw new Error("A project must contain between 1 and 50 source files.");
      }
      const restored = {};
      let totalBytes = 0;
      for (const [savedName, content] of Object.entries(value)) {
        const name = migrateFilename(savedName);
        if (!validFilename(name) || typeof content !== "string" ||
            Object.keys(restored).some(existing => existing.toLowerCase() === name.toLowerCase())) {
          throw new Error("Project contains an invalid or duplicate filename.");
        }
        restored[name] = content;
        totalBytes += new Blob([content]).size;
      }
      if (totalBytes > maxProjectBytes) {
        throw new Error("Project source must total no more than 64 KB.");
      }
      return restored;
    }

    try {
      const saved = localStorage.getItem(storageKey);
      if (saved !== null) {
        const workspace = JSON.parse(saved);
        if (!workspace || typeof workspace !== "object" || !workspace.projects ||
            typeof workspace.projects !== "object" || Array.isArray(workspace.projects) ||
            Object.keys(workspace.projects).length === 0) {
          throw new Error("Saved projects have an invalid format.");
        }
        const restoredProjects = {};
        for (const [name, project] of Object.entries(workspace.projects)) {
          if (!validProjectName(name) || !project || typeof project !== "object") {
            throw new Error("Saved projects contain an invalid project name.");
          }
          const restoredFiles = validateProjectFiles(project.files);
          const savedActiveName = migrateFilename(project.activeFile || "");
          restoredProjects[name] = {
            files: restoredFiles,
            activeFile: restoredFiles[savedActiveName] !== undefined
              ? savedActiveName
              : Object.keys(restoredFiles)[0]
          };
          migratedWorkspace ||= savedActiveName !== project.activeFile ||
            restoredProjects[name].activeFile !== project.activeFile ||
            Object.keys(restoredFiles).some(fileName => !Object.hasOwn(project.files, fileName));
        }
        projects = restoredProjects;
        activeProject = Object.hasOwn(projects, workspace.activeProject)
          ? workspace.activeProject
          : Object.keys(projects)[0];
        files = projects[activeProject].files;
        activeFile = projects[activeProject].activeFile;
      } else {
        const legacySaved = localStorage.getItem(legacyStorageKey);
        if (legacySaved !== null) {
          const legacy = JSON.parse(legacySaved);
          const restoredFiles = validateProjectFiles(legacy.files);
          const savedActiveName = migrateFilename(legacy.activeFile || "");
          projects = {
            "My first project": {
              files: restoredFiles,
              activeFile: restoredFiles[savedActiveName] !== undefined
                ? savedActiveName
                : Object.keys(restoredFiles)[0]
            }
          };
          activeProject = "My first project";
          files = projects[activeProject].files;
          activeFile = projects[activeProject].activeFile;
          migratedWorkspace = true;
        }
      }
    } catch (error) {
      saveStatus.textContent = `Could not restore saved projects: ${error.message}`;
      saveStatus.className = "hint error";
    }

    function saveWorkspace() {
      try {
        projects[activeProject] = { files, activeFile };
        localStorage.setItem(storageKey, JSON.stringify({ projects, activeProject }));
        saveStatus.textContent = "Saved in this browser";
        saveStatus.className = "hint success";
      } catch (error) {
        saveStatus.textContent = `Could not save workspace: ${error.message}`;
        saveStatus.className = "hint error";
      }
    }

    function renderOutput() {
      outputLabel.textContent = `Program output · ${activeFile}`;
      output.textContent = outputsByFile[activeFile] ?? "(this file has no output from the latest run)";
    }

    async function checkProject() {
      const sequence = ++checkSequence;
      helperStatus.className = "helper-status";
      helperStatus.lastElementChild.textContent = "Checking project…";
      try {
        const response = await fetch("/api/check", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ files })
        });
        const result = await response.json();
        if (sequence !== checkSequence) return;
        helperDiagnostics.textContent = result.error || "No syntax or name errors found.";
        helperStatus.className = `helper-status ${result.ok ? "good" : "bad"}`;
        helperStatus.lastElementChild.textContent = result.ok ? "Looks good" : "Suggestions available";
      } catch (error) {
        if (sequence !== checkSequence) return;
        helperDiagnostics.textContent = `The local checker could not be reached: ${error}`;
        helperStatus.className = "helper-status bad";
        helperStatus.lastElementChild.textContent = "Check unavailable";
      }
    }

    function scheduleCheck() {
      clearTimeout(checkTimer);
      checkSequence++;
      checkTimer = setTimeout(checkProject, 350);
    }

    function renderFiles() {
      projectSelect.replaceChildren();
      for (const name of Object.keys(projects).sort((left, right) => left.localeCompare(right))) {
        const option = document.createElement("option");
        option.value = name;
        option.textContent = name;
        projectSelect.append(option);
      }
      projectSelect.value = activeProject;
      deleteProjectButton.disabled = Object.keys(projects).length <= 1;
      fileList.replaceChildren();
      const names = Object.keys(files).sort((left, right) => {
        if (left === "main.ponk") return -1;
        if (right === "main.ponk") return 1;
        return left.localeCompare(right);
      });
      for (const name of names) {
        const item = document.createElement("button");
        item.type = "button";
        item.className = `file-item${name === activeFile ? " active" : ""}`;
        item.textContent = name;
        item.setAttribute("aria-current", name === activeFile ? "page" : "false");
        item.addEventListener("click", () => openFile(name));
        fileList.append(item);
      }
      activeName.textContent = activeFile;
      source.value = files[activeFile];
      deleteButton.disabled = names.length <= 1;
      renderOutput();
    }

    function openFile(name) {
      if (name === activeFile) return;
      clearPreview();
      activeFile = name;
      renderFiles();
      saveWorkspace();
      scheduleCheck();
    }

    function clearPreview() {
      previewSequence++;
      previewPanel.hidden = true;
      previewFrame.srcdoc = "";
      previewButton.disabled = false;
      previewToggle.disabled = true;
      previewToggle.setAttribute("aria-expanded", "false");
      previewToggle.textContent = "Show preview";
    }

    function showStatus(message, isError = false) {
      status.className = isError ? "hint error" : "hint success";
      status.textContent = message;
    }

    function projectNameExists(name) {
      return Object.keys(projects).some(existing => existing.toLowerCase() === name.toLowerCase());
    }

    function switchProject(name) {
      if (!Object.hasOwn(projects, name) || name === activeProject) return;
      saveWorkspace();
      clearPreview();
      activeProject = name;
      files = projects[name].files;
      activeFile = projects[name].activeFile;
      outputsByFile = {};
      renderFiles();
      saveWorkspace();
      scheduleCheck();
    }

    function uniqueProjectName(name) {
      let candidate = name.slice(0, maxProjectNameLength);
      let suffix = 2;
      while (projectNameExists(candidate)) {
        const ending = ` ${suffix++}`;
        candidate = `${name.slice(0, maxProjectNameLength - ending.length)}${ending}`;
      }
      return candidate;
    }

    newProjectButton.addEventListener("click", () => {
      const name = prompt("New project name:", "My project");
      if (name === null) return;
      const trimmedName = name.trim();
      if (!validProjectName(trimmedName)) {
        showStatus("Use 1–40 letters, numbers, spaces, hyphens, or underscores for a project name.", true);
        return;
      }
      if (projectNameExists(trimmedName)) {
        showStatus("A project with that name already exists.", true);
        return;
      }
      projects[trimmedName] = { files: cloneDefaultFiles(), activeFile: "main.ponk" };
      switchProject(trimmedName);
      showStatus(`Created project “${trimmedName}”.`);
    });

    projectSelect.addEventListener("change", () => switchProject(projectSelect.value));

    renameProjectButton.addEventListener("click", () => {
      const name = prompt("Rename project:", activeProject);
      if (name === null) return;
      const trimmedName = name.trim();
      if (trimmedName === activeProject) return;
      if (!validProjectName(trimmedName)) {
        showStatus("Use 1–40 letters, numbers, spaces, hyphens, or underscores for a project name.", true);
        return;
      }
      if (projectNameExists(trimmedName)) {
        showStatus("A project with that name already exists.", true);
        return;
      }
      projects[trimmedName] = projects[activeProject];
      delete projects[activeProject];
      activeProject = trimmedName;
      renderFiles();
      saveWorkspace();
      showStatus(`Project renamed to “${trimmedName}”.`);
    });

    deleteProjectButton.addEventListener("click", () => {
      if (Object.keys(projects).length <= 1 ||
          !confirm(`Delete the project “${activeProject}” and all its files?`)) return;
      delete projects[activeProject];
      activeProject = Object.keys(projects)[0];
      files = projects[activeProject].files;
      activeFile = projects[activeProject].activeFile;
      outputsByFile = {};
      clearPreview();
      renderFiles();
      saveWorkspace();
      scheduleCheck();
    });

    exportProjectButton.addEventListener("click", () => {
      saveWorkspace();
      const project = {
        format: "ponk-studio-project",
        version: 1,
        name: activeProject,
        files
      };
      const blob = new Blob([JSON.stringify(project, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${activeProject.replace(/[^A-Za-z0-9_-]+/g, "-")}.ponkproj.json`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 0);
      showStatus(`Exported “${activeProject}”.`);
    });

    importProjectButton.addEventListener("click", () => projectPicker.click());
    projectPicker.addEventListener("change", async () => {
      const selected = projectPicker.files?.[0];
      if (!selected) return;
      try {
        const imported = JSON.parse(await selected.text());
        if (!imported || imported.format !== "ponk-studio-project" ||
            imported.version !== 1 || typeof imported.name !== "string") {
          throw new Error("This is not a supported Ponk Studio project file.");
        }
        const importedFiles = validateProjectFiles(imported.files);
        const baseName = validProjectName(imported.name.trim())
          ? imported.name.trim()
          : "Imported project";
        const name = uniqueProjectName(baseName);
        projects[name] = {
          files: importedFiles,
          activeFile: importedFiles["main.ponk"] !== undefined
            ? "main.ponk"
            : Object.keys(importedFiles)[0]
        };
        switchProject(name);
        showStatus(`Imported project “${name}”.`);
      } catch (error) {
        showStatus(`Could not import project: ${error.message}`, true);
      } finally {
        projectPicker.value = "";
      }
    });

    importFilesButton.addEventListener("click", () => filePicker.click());
    filePicker.addEventListener("change", async () => {
      const selected = Array.from(filePicker.files || []);
      if (!selected.length) return;
      try {
        const importedFiles = {};
        const duplicateNames = new Set();
        for (const file of selected) {
          if (!validFilename(file.name)) {
            throw new Error(`“${file.name}” is not a valid .ponk filename.`);
          }
          const normalizedName = file.name.toLowerCase();
          if (duplicateNames.has(normalizedName)) {
            throw new Error(`“${file.name}” was selected more than once.`);
          }
          duplicateNames.add(normalizedName);
          importedFiles[file.name] = await file.text();
        }
        const collisions = Object.keys(importedFiles).filter(importedName =>
          Object.keys(files).some(existing => existing.toLowerCase() === importedName.toLowerCase())
        );
        if (collisions.length && !confirm(`Replace these project files?\\n${collisions.join("\\n")}`)) {
          return;
        }
        const combined = { ...files };
        for (const [importedName, content] of Object.entries(importedFiles)) {
          const oldName = Object.keys(combined).find(existing =>
            existing.toLowerCase() === importedName.toLowerCase()
          );
          if (oldName) delete combined[oldName];
          combined[importedName] = content;
        }
        validateProjectFiles(combined);
        files = combined;
        activeFile = selected[0].name;
        clearPreview();
        renderFiles();
        saveWorkspace();
        scheduleCheck();
        showStatus(`Imported ${selected.length} file${selected.length === 1 ? "" : "s"}.`);
      } catch (error) {
        showStatus(`Could not import files: ${error.message}`, true);
      } finally {
        filePicker.value = "";
      }
    });

    document.querySelector("#new-file").addEventListener("click", () => {
      const name = prompt("New file name (end it with .ponk):", "new-file.ponk");
      if (name === null) return;
      if (!validFilename(name)) {
        status.className = "hint error";
        status.textContent = "Use a simple filename ending in .ponk.";
        return;
      }
      if (Object.keys(files).length >= maxProjectFiles) {
        showStatus(`A project can contain no more than ${maxProjectFiles} files.`, true);
        return;
      }
      if (Object.keys(files).some(existing => existing.toLowerCase() === name.toLowerCase())) {
        showStatus("A file with that name already exists.", true);
        return;
      }
      files[name] = "";
      clearPreview();
      activeFile = name;
      renderFiles();
      saveWorkspace();
      scheduleCheck();
      source.focus();
    });

    renameButton.addEventListener("click", () => {
      const name = prompt("Rename file:", activeFile);
      if (name === null || name === activeFile) return;
      if (!validFilename(name)) {
        status.className = "hint error";
        status.textContent = "Use a simple filename ending in .ponk.";
        return;
      }
      if (Object.keys(files).some(existing => existing !== activeFile &&
          existing.toLowerCase() === name.toLowerCase())) {
        showStatus("A file with that name already exists.", true);
        return;
      }
      clearPreview();
      files[name] = files[activeFile];
      delete files[activeFile];
      if (Object.hasOwn(outputsByFile, activeFile)) {
        outputsByFile[name] = outputsByFile[activeFile];
        delete outputsByFile[activeFile];
      }
      activeFile = name;
      renderFiles();
      saveWorkspace();
      scheduleCheck();
    });

    deleteButton.addEventListener("click", () => {
      if (Object.keys(files).length <= 1 || !confirm(`Delete ${activeFile}?`)) return;
      clearPreview();
      delete files[activeFile];
      delete outputsByFile[activeFile];
      activeFile = Object.keys(files)[0];
      renderFiles();
      saveWorkspace();
      scheduleCheck();
    });

    async function runProgram() {
      saveWorkspace();
      button.disabled = true;
      button.textContent = "Running...";
      output.classList.remove("error");
      diagnostics.classList.remove("error");
      status.className = "hint";
      status.textContent = "Compiling and running...";
      output.textContent = "Compiling and running...";
      diagnostics.textContent = "";
      const started = performance.now();
      try {
        const response = await fetch("/api/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ files })
        });
        const result = await response.json();
        outputsByFile = result.outputs || {};
        renderOutput();
        diagnostics.textContent = result.error || "(no errors)";
        diagnostics.classList.toggle("error", Boolean(result.error));
        status.className = result.ok ? "hint success" : "hint error";
        status.textContent = `${result.ok ? "Succeeded" : "Failed"} · ${result.duration_ms} ms`;
      } catch (error) {
        outputsByFile = {};
        renderOutput();
        diagnostics.textContent = `Could not contact the local compiler: ${error}`;
        diagnostics.classList.add("error");
        status.className = "hint error";
        status.textContent = `Request failed · ${Math.round(performance.now() - started)} ms`;
      } finally {
        button.disabled = false;
        button.textContent = "Run program";
      }
    }

    async function previewWebsite() {
      const filename = activeFile;
      const requestSequence = ++previewSequence;
      previewButton.disabled = true;
      previewPanel.hidden = false;
      previewToggle.setAttribute("aria-expanded", "true");
      previewToggle.textContent = "Hide preview";
      previewToggle.disabled = true;
      previewFrame.srcdoc = "";
      status.className = "hint";
      status.textContent = "Building website preview...";
      diagnostics.textContent = "";
      try {
        const response = await fetch("/api/preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ files: { [filename]: files[filename] } })
        });
        const result = await response.json();
        if (requestSequence !== previewSequence || filename !== activeFile) return;
        if (!result.ok) {
          previewPanel.hidden = true;
          previewToggle.setAttribute("aria-expanded", "false");
          previewToggle.textContent = "Show preview";
          diagnostics.textContent = result.error || "Could not build the website preview.";
          diagnostics.classList.add("error");
          status.className = "hint error";
          status.textContent = "Preview failed";
          return;
        }
        previewFrame.srcdoc = result.html;
        previewToggle.disabled = false;
        diagnostics.className = "";
        diagnostics.textContent = "(website compiled successfully)";
        status.className = "hint success";
        status.textContent = `Preview ready · ${result.duration_ms} ms`;
      } catch (error) {
        if (requestSequence !== previewSequence || filename !== activeFile) return;
        previewPanel.hidden = true;
        previewToggle.setAttribute("aria-expanded", "false");
        previewToggle.textContent = "Show preview";
        diagnostics.textContent = `Could not build preview: ${error}`;
        diagnostics.classList.add("error");
        status.className = "hint error";
        status.textContent = "Preview failed";
      } finally {
        if (requestSequence === previewSequence) previewButton.disabled = false;
      }
    }

    function updateDebugControls() {
      const hasPrevious = debugIndex > 0;
      const hasNext = debugIndex < debugSteps.length - 1;
      debugBackButton.disabled = !hasPrevious;
      debugStepButton.disabled = !hasNext;
      debugContinueButton.disabled = !hasNext;
    }

    function showDebugStep(index) {
      if (index < 0 || index >= debugSteps.length) return;
      debugIndex = index;
      const step = debugSteps[index];
      if (step.filename && files[step.filename] !== undefined && step.filename !== activeFile) {
        openFile(step.filename);
      }
      const lines = source.value.split("\\n");
      const start = lines.slice(0, step.line - 1).reduce((total, line) => total + line.length + 1, 0);
      source.focus();
      source.setSelectionRange(start, start + (lines[step.line - 1] || "").length);
      debugPosition.textContent = `Step ${index + 1}/${debugSteps.length} · ${step.filename ? `${step.filename}:` : ""}${step.line}`;
      debugVariables.textContent = JSON.stringify(step.variables, null, 2);
      updateDebugControls();
    }

    async function debugProgram() {
      debugButton.disabled = true;
      debugButton.textContent = "Recording...";
      saveWorkspace();
      status.className = "hint";
      status.textContent = "Running program and recording steps...";
      outputsByFile = {};
      renderOutput();
      diagnostics.textContent = "";
      try {
        const response = await fetch("/api/debug", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ files })
        });
        const result = await response.json();
        debugSteps = result.steps || [];
        debugIndex = -1;
        outputsByFile = result.outputs || {};
        renderOutput();
        diagnostics.textContent = result.error || "(no runtime errors)";
        diagnostics.classList.toggle("error", Boolean(result.error));
        if (debugSteps.length) {
          showDebugStep(0);
        } else {
          debugPosition.textContent = result.error ? "No steps recorded" : "No executable lines to step";
          debugVariables.textContent = "{}";
        }
        status.className = result.ok ? "hint success" : "hint error";
        status.textContent = `${result.ok ? "Debug trace ready" : "Debug run failed"} · ${result.duration_ms ?? 0} ms`;
      } catch (error) {
        diagnostics.textContent = `Could not contact the local debugger: ${error}`;
        diagnostics.classList.add("error");
        status.className = "hint error";
        status.textContent = "Debug request failed";
      } finally {
        debugButton.disabled = false;
        debugButton.textContent = "Debug";
        updateDebugControls();
      }
    }

    clearButton.addEventListener("click", () => {
      delete outputsByFile[activeFile];
      renderOutput();
      diagnostics.textContent = "";
      status.className = "hint";
      status.textContent = "Console cleared";
    });
    copyButton.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(output.textContent);
        status.className = "hint success";
        status.textContent = "Output copied";
      } catch {
        status.className = "hint error";
        status.textContent = "Clipboard access is unavailable";
      }
    });
    button.addEventListener("click", runProgram);
    previewButton.addEventListener("click", previewWebsite);
    previewToggle.addEventListener("click", () => {
      previewPanel.hidden = !previewPanel.hidden;
      const expanded = !previewPanel.hidden;
      previewToggle.setAttribute("aria-expanded", String(expanded));
      previewToggle.textContent = expanded ? "Hide preview" : "Show preview";
    });
    debuggerToggle.addEventListener("click", () => {
      debuggerPanel.hidden = !debuggerPanel.hidden;
      const expanded = !debuggerPanel.hidden;
      debuggerToggle.setAttribute("aria-expanded", String(expanded));
      debuggerToggle.textContent = expanded ? "Hide debugger" : "Show debugger";
    });
    consoleToggle.addEventListener("click", () => {
      consolePanel.hidden = !consolePanel.hidden;
      const expanded = !consolePanel.hidden;
      consoleToggle.setAttribute("aria-expanded", String(expanded));
      consoleToggle.textContent = expanded ? "Hide console" : "Show console";
    });
    debugButton.addEventListener("click", debugProgram);
    debugBackButton.addEventListener("click", () => showDebugStep(debugIndex - 1));
    debugStepButton.addEventListener("click", () => showDebugStep(debugIndex + 1));
    debugContinueButton.addEventListener("click", () => showDebugStep(debugSteps.length - 1));
    source.addEventListener("keydown", event => {
      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") runProgram();
    });
    source.addEventListener("input", () => {
      files[activeFile] = source.value;
      saveWorkspace();
      scheduleCheck();
    });
    renderFiles();
    scheduleCheck();
    if (migratedWorkspace) saveWorkspace();
  </script>
</body>
</html>
"""


def _process_limits() -> None:
    if os.name != "posix":
        return
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (PLAYGROUND_TIMEOUT_SECONDS, PLAYGROUND_TIMEOUT_SECONDS))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_OUTPUT_BYTES, MAX_OUTPUT_BYTES))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _outputs_from_stderr(
    stderr: str,
    source_map: dict[int, tuple[str, int]] | None,
    combined_output: str,
) -> tuple[dict[str, str], str]:
    outputs: dict[str, str] = {}
    messages: list[str] = []
    prefix = "PONK_OUTPUT_EVENT:"
    for line in stderr.splitlines(keepends=True):
        if not line.startswith(prefix):
            messages.append(line)
            continue
        record = json.loads(line[len(prefix) :])
        filename, _ = (source_map or {}).get(record["line"], ("main.ponk", record["line"]))
        outputs[filename] = outputs.get(filename, "") + record["output"] + "\n"
    if not outputs and combined_output:
        outputs["main.ponk"] = combined_output
    return outputs, "".join(messages)


def _run_source(
    source: str,
    source_map: dict[int, tuple[str, int]] | None = None,
) -> tuple[int, dict[str, Any]]:
    from src.cli import _compile_source

    started = time.perf_counter()
    try:
        generated = _compile_source(source, "python", "<playground>")
    except ValueError as error:
        message = str(error)
        if source_map:
            message = re.sub(
                r"(?m)^Line (\d+)(?=[:,])",
                lambda match: _format_source_location(int(match.group(1)), source_map),
                message,
            )
        return 400, {
            "ok": False,
            "output": "",
            "outputs": {},
            "error": message,
            "duration_ms": round((time.perf_counter() - started) * 1000),
        }

    run_environment = os.environ.copy()
    run_environment["_PONK_STUDIO_OUTPUTS"] = "1" if source_map is not None else "0"
    with tempfile.TemporaryDirectory(prefix="ponk-playground-") as directory:
        program = Path(directory) / "program.py"
        program.write_text(generated, encoding="utf-8")
        with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
            try:
                result = subprocess.run(
                    [sys.executable, "-I", str(program)],
                    cwd=directory,
                    stdout=stdout_file,
                    stderr=stderr_file,
                    check=False,
                    timeout=PLAYGROUND_TIMEOUT_SECONDS,
                    preexec_fn=_process_limits if os.name == "posix" else None,
                    env=run_environment,
                )
            except subprocess.TimeoutExpired:
                stdout = _read_output(stdout_file)
                stderr = _read_output(stderr_file)
                outputs, _ = _outputs_from_stderr(stderr, source_map, stdout)
                return 408, {
                    "ok": False,
                    "output": stdout,
                    "outputs": outputs,
                    "error": f"Program exceeded the {PLAYGROUND_TIMEOUT_SECONDS}-second time limit.",
                    "duration_ms": round((time.perf_counter() - started) * 1000),
                }
            stdout = _read_output(stdout_file)
            stderr = _read_output(stderr_file)
    outputs, error = _outputs_from_stderr(stderr, source_map, stdout)
    if result.returncode:
        return 200, {
            "ok": False,
            "output": stdout,
            "outputs": outputs,
            "error": error or f"Program exited with status {result.returncode}.",
            "duration_ms": round((time.perf_counter() - started) * 1000),
        }
    return 200, {
        "ok": True,
        "output": stdout,
        "outputs": outputs,
        "error": "",
        "duration_ms": round((time.perf_counter() - started) * 1000),
    }


def _check_source(
    source: str,
    source_map: dict[int, tuple[str, int]] | None = None,
) -> tuple[int, dict[str, Any]]:
    from src.cli import _compile_source

    try:
        _compile_source(source, "python", "<playground>")
    except ValueError as error:
        message = str(error)
        if source_map:
            message = re.sub(
                r"(?m)^Line (\d+)(?=[:,])",
                lambda match: _format_source_location(int(match.group(1)), source_map),
                message,
            )
        return 400, {"ok": False, "error": message}
    return 200, {"ok": True, "error": ""}


def _run_source_debug(
    source: str,
    source_map: dict[int, tuple[str, int]] | None = None,
) -> tuple[int, dict[str, Any]]:
    from src.cli import _compile_source

    started = time.perf_counter()
    try:
        generated = _compile_source(source, "python", "<playground>")
    except ValueError as error:
        message = str(error)
        if source_map:
            message = re.sub(
                r"(?m)^Line (\d+)(?=[:,])",
                lambda match: _format_source_location(int(match.group(1)), source_map),
                message,
            )
        return 400, {"ok": False, "output": "", "outputs": {}, "error": message, "steps": []}

    runner_source = f'''import json
import math
import re
import runpy
import sys
from pathlib import Path

program_path = str(Path(sys.argv[1]).resolve())
trace_path = sys.argv[2]
line_map = {{}}
ponk_line = None
for generated_line, text in enumerate(Path(program_path).read_text(encoding="utf-8").splitlines(), 1):
    match = re.fullmatch(r"# ponk-line:(\\d+)", text.strip())
    if match:
        ponk_line = int(match.group(1))
    elif ponk_line is not None:
        line_map[generated_line] = ponk_line

steps = []
error = ""
trace_truncated = False

def display(value):
    if value is None or isinstance(value, (bool, int, str)):
        return value[:80] if isinstance(value, str) else value
    if isinstance(value, float) and math.isfinite(value):
        return value
    return repr(value)[:120]

def snapshot(frame):
    variables = {{}}
    for name, value in sorted(frame.f_locals.items()):
        if name.startswith("_") or name == "math":
            continue
        variables[name] = display(value)
        if len(variables) >= {MAX_DEBUG_VARIABLES}:
            break
    return variables

def trace(frame, event, arg):
    global trace_truncated
    if event == "line" and frame.f_code.co_filename == program_path:
        source_line = line_map.get(frame.f_lineno)
        if source_line is not None:
            if len(steps) >= {MAX_DEBUG_STEPS}:
                trace_truncated = True
            else:
                steps.append({{"line": source_line, "variables": snapshot(frame)}})
    return trace

sys.settrace(trace)
try:
    runpy.run_path(program_path, run_name="__main__")
except BaseException as exception:
    error = f"{{type(exception).__name__}}: {{exception}}"
finally:
    sys.settrace(None)
    with open(trace_path, "w", encoding="utf-8") as trace_file:
        json.dump({{"steps": steps, "error": error, "truncated": trace_truncated}}, trace_file)
'''
    run_environment = os.environ.copy()
    run_environment["_PONK_STUDIO_OUTPUTS"] = "1" if source_map is not None else "0"
    with tempfile.TemporaryDirectory(prefix="ponk-debug-") as directory:
        program = Path(directory) / "program.py"
        runner = Path(directory) / "debug_runner.py"
        trace_path = Path(directory) / "trace.json"
        program.write_text(generated, encoding="utf-8")
        runner.write_text(runner_source, encoding="utf-8")
        with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
            try:
                result = subprocess.run(
                    [sys.executable, "-I", str(runner), str(program), str(trace_path)],
                    cwd=directory,
                    stdout=stdout_file,
                    stderr=stderr_file,
                    check=False,
                    timeout=PLAYGROUND_TIMEOUT_SECONDS,
                    preexec_fn=_process_limits if os.name == "posix" else None,
                    env=run_environment,
                )
            except subprocess.TimeoutExpired:
                stdout = _read_output(stdout_file)
                stderr = _read_output(stderr_file)
                outputs, _ = _outputs_from_stderr(stderr, source_map, stdout)
                return 408, {
                    "ok": False,
                    "output": stdout,
                    "outputs": outputs,
                    "error": f"Program exceeded the {PLAYGROUND_TIMEOUT_SECONDS}-second time limit.",
                    "steps": [],
                    "duration_ms": round((time.perf_counter() - started) * 1000),
                }
            stdout = _read_output(stdout_file)
            stderr = _read_output(stderr_file)
        trace_result = json.loads(trace_path.read_text(encoding="utf-8")) if trace_path.is_file() else {}

    outputs, stderr = _outputs_from_stderr(stderr, source_map, stdout)
    steps = trace_result.get("steps", [])
    for step in steps:
        location = (source_map or {}).get(step["line"])
        if location:
            step["filename"], step["line"] = location
        else:
            step["filename"] = ""
    error = trace_result.get("error", "")
    if result.returncode and not error:
        error = stderr or f"Program exited with status {result.returncode}."
    if trace_result.get("truncated"):
        error = (error + "\n" if error else "") + f"Trace stopped after {MAX_DEBUG_STEPS} steps."
    return 200, {
        "ok": result.returncode == 0 and not error,
        "output": stdout,
        "outputs": outputs,
        "error": error,
        "steps": steps,
        "duration_ms": round((time.perf_counter() - started) * 1000),
    }


def _preview_source(
    source: str,
    source_map: dict[int, tuple[str, int]] | None = None,
) -> tuple[int, dict[str, Any]]:
    from src.cli import _compile_source

    started = time.perf_counter()
    try:
        html = _compile_source(source, "web", "<playground>")
    except ValueError as error:
        message = str(error)
        if source_map:
            message = re.sub(
                r"(?m)^Line (\d+)(?=[:,])",
                lambda match: _format_source_location(int(match.group(1)), source_map),
                message,
            )
        return 400, {"ok": False, "html": "", "error": message}
    return 200, {
        "ok": True,
        "html": html,
        "error": "",
        "duration_ms": round((time.perf_counter() - started) * 1000),
    }


def _format_source_location(line: int, source_map: dict[int, tuple[str, int]]) -> str:
    location = source_map.get(line)
    if location is None:
        return f"Line {line}"
    filename, local_line = location
    return f"{filename}:{local_line}"


def _merge_project_files(files: dict[str, Any]) -> tuple[str, dict[int, tuple[str, int]]]:
    if not files:
        raise ValueError("Project must contain at least one source file.")
    if len(files) > MAX_PROJECT_FILES:
        raise ValueError(f"Project cannot contain more than {MAX_PROJECT_FILES} files.")

    total_bytes = 0
    for filename, content in files.items():
        if not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9 _-]{0,55}\.ponk", filename, re.IGNORECASE
        ):
            raise ValueError("Project filenames must be simple names ending in .ponk.")
        if not isinstance(content, str):
            raise ValueError(f"Source for {filename} must be a string.")
        total_bytes += len(content.encode("utf-8"))
    if total_bytes > MAX_SOURCE_BYTES:
        raise ValueError(f"Project source must total no more than {MAX_SOURCE_BYTES} bytes.")

    module_names = {
        "_".join(re.findall(r"[A-Za-z0-9_]+", Path(filename).stem.lower()))
        for filename in files
    }
    for filename, content in files.items():
        for line_number, text in enumerate(content.splitlines(), 1):
            match = re.fullmatch(
                r"\s*(?:use|import)\s+([A-Za-z][A-Za-z0-9 _-]*)\.?\s*",
                text,
                re.IGNORECASE,
            )
            if match:
                module_name = "_".join(re.findall(r"[A-Za-z0-9_]+", match.group(1).lower()))
                if module_name not in module_names:
                    raise ValueError(
                        f"{filename}:{line_number}: module '{match.group(1).strip()}' "
                        "was not found. Add a matching .ponk file to this project."
                    )

    lines: list[str] = []
    source_map: dict[int, tuple[str, int]] = {}
    ordered_names = sorted(files, key=lambda name: (name != "main.ponk", name.lower()))
    for filename in ordered_names:
        for local_line, text in enumerate(files[filename].splitlines(), 1):
            lines.append(text)
            source_map[len(lines)] = (filename, local_line)
    return "\n".join(lines), source_map


def _read_output(stream: Any) -> str:
    stream.seek(0)
    return stream.read(MAX_OUTPUT_BYTES).decode("utf-8", errors="replace")


class PlaygroundHandler(BaseHTTPRequestHandler):
    server_version = "PonkPlayground"

    def do_GET(self) -> None:
        if not self._valid_local_request() or self.path != "/":
            self.send_error(404)
            return
        body = _PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if not self._valid_local_request():
            self._send_json(403, {"ok": False, "output": "", "error": "Requests must come from this local playground."})
            return
        if self.path not in {"/api/check", "/api/run", "/api/preview", "/api/debug"}:
            self._send_json(404, {"ok": False, "output": "", "error": "Unknown endpoint."})
            return
        if self.headers.get_content_type() != "application/json":
            self._send_json(415, {"ok": False, "output": "", "error": "Send the source as application/json."})
            return
        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(400, {"ok": False, "output": "", "error": "A valid Content-Length header is required."})
            return
        if content_length < 0 or content_length > MAX_REQUEST_BYTES:
            self._send_json(413, {"ok": False, "output": "", "error": f"Request must be no larger than {MAX_REQUEST_BYTES} bytes."})
            return
        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"ok": False, "output": "", "error": "Request body must be valid JSON."})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"ok": False, "output": "", "error": "JSON body must be an object."})
            return
        if "files" in payload:
            if not isinstance(payload["files"], dict):
                self._send_json(400, {"ok": False, "output": "", "error": "Project files must be a filename-to-source object."})
                return
            try:
                project_source, source_map = _merge_project_files(payload["files"])
            except ValueError as error:
                self._send_json(400, {"ok": False, "output": "", "error": str(error)})
                return
            source = project_source
        else:
            if not isinstance(payload.get("source"), str):
                self._send_json(400, {"ok": False, "output": "", "error": "JSON body must contain a source string or project files."})
                return
            if len(payload["source"].encode("utf-8")) > MAX_SOURCE_BYTES:
                self._send_json(413, {"ok": False, "output": "", "error": f"Source must be no larger than {MAX_SOURCE_BYTES} bytes."})
                return
            source = payload["source"]
            source_map = None
        if self.path == "/api/check":
            status, result = _check_source(source, source_map)
        elif self.path == "/api/preview":
            status, result = _preview_source(source, source_map)
        elif self.path == "/api/debug":
            status, result = _run_source_debug(source, source_map)
        else:
            status, result = _run_source(source, source_map)
        self._send_json(status, result)

    def _valid_local_request(self) -> bool:
        port = self.server.server_port
        host = self.headers.get("Host", "")
        if not (
            self._is_loopback_authority(host, port)
            or self._is_trusted_forwarded_authority(host, port)
        ):
            return False
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        try:
            parsed_origin = urlsplit(origin)
            if parsed_origin.path not in {"", "/"} or parsed_origin.username or parsed_origin.password:
                return False
            if (
                parsed_origin.scheme == "http"
                and self._is_loopback_authority(parsed_origin.netloc, port)
            ):
                return True
            if (
                parsed_origin.scheme == "https"
                and self._is_trusted_forwarded_authority(parsed_origin.netloc, port)
                and parsed_origin.hostname
                and parsed_origin.hostname.lower() == urlsplit("//" + host).hostname.lower()
            ):
                return True
            return False
        except ValueError:
            return False

    @staticmethod
    def _is_loopback_authority(authority: str, port: int) -> bool:
        try:
            parsed = urlsplit("//" + authority)
            hostname = parsed.hostname
            if (
                not hostname
                or parsed.port != port
                or parsed.path
                or parsed.username
                or parsed.password
            ):
                return False
            if hostname.lower() == "localhost":
                return True
            return ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            return False

    @staticmethod
    def _is_trusted_forwarded_authority(authority: str, port: int) -> bool:
        try:
            parsed = urlsplit("//" + authority)
            hostname = parsed.hostname
            if (
                not hostname
                or parsed.path
                or parsed.username
                or parsed.password
            ):
                return False
            if parsed.port is not None and parsed.port not in {port, 80, 443}:
                return False
            hostname = hostname.lower()
            forwarding_domain = os.environ.get(
                "GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", ""
            ).lower().strip(".")
            trusted_suffixes = (
                forwarding_domain,
                "app.github.dev",
                "github.dev",
                "githubpreview.dev",
                "vscode.dev",
            )
            return any(
                suffix and (hostname == suffix or hostname.endswith("." + suffix))
                for suffix in trusted_suffixes
            )
        except ValueError:
            return False

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        print(f"playground: {format % args}", file=sys.stderr)


def serve(port: int = 8000) -> None:
    if not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535.")
    server = HTTPServer(("127.0.0.1", port), PlaygroundHandler)
    print(f"Ponk Playground running at http://127.0.0.1:{port} (press Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Ponk Playground.")
    finally:
        server.server_close()
