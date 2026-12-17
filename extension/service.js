// Legacy v0.2.2 transport only.
window.clearanceBridge.request=async function(path,body) {
  try {
    return await eda.sys_ClientUrl.request('http://127.0.0.1:8777/extension'+path,
      'POST',JSON.stringify(body),{headers:{'Content-Type':'application/json','X-Clearance-Key':'__PAIRING_KEY__'}})
  } catch (err) {
    throw Error('请检查本机 extension_server.py 服务、配对包和扩展的外部交互授权。'+err.message)
  }
}
