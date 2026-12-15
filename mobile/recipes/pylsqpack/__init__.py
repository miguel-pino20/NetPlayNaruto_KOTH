from pythonforandroid.recipe import PyProjectRecipe


class PylsqpackRecipe(PyProjectRecipe):
    version = '0.3.24'
    url = 'https://files.pythonhosted.org/packages/source/p/pylsqpack/pylsqpack-{version}.tar.gz'


recipe = PylsqpackRecipe()
