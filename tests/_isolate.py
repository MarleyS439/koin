"""Imported first by every test module: points HOME and the XDG folders to a
throwaway directory and disables the system password vault, so the tests can
never read or write the real Koin data, backups or KWallet."""

import atexit
import os
import shutil
import tempfile

_home = tempfile.mkdtemp(prefix="koin-tests-")
atexit.register(shutil.rmtree, _home, True)
os.environ["HOME"] = _home
for _var, _sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share"), ("XDG_CACHE_HOME", ".cache")):
    os.environ[_var] = os.path.join(_home, _sub)
os.environ["XDG_DOCUMENTS_DIR"] = os.path.join(_home, "Documents")
os.environ["KOIN_NO_KEYRING"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
