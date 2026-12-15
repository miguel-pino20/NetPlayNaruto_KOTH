from pythonforandroid.recipe import PythonRecipe


class PyOpenSSLRecipe(PythonRecipe):
    version = '25.3.0'
    url = 'https://files.pythonhosted.org/packages/source/p/pyopenssl/pyopenssl-{version}.tar.gz'
    depends = ['cryptography', 'setuptools']
    site_packages_name = 'OpenSSL'
    setup_extra_args = ["--no-deps"]
    call_hostpython_via_targetpython = False


recipe = PyOpenSSLRecipe()
