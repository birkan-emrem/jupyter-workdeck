(function(root){
  'use strict';
  function normPath(path){return String(path||'/').replace(/\/+$/,'')||'/'}
  function isInsideRoot(path,rootPath){let p=normPath(path),r=normPath(rootPath);return p===r||p.startsWith(r==='/'?'/':r+'/')}
  function parentOf(path){let q=normPath(path);let i=q.lastIndexOf('/');return i<=0?'/':q.slice(0,i)}
  root.WorkdeckPathUtils=Object.freeze({normPath,isInsideRoot,parentOf});
})(typeof globalThis!=='undefined'?globalThis:this);
