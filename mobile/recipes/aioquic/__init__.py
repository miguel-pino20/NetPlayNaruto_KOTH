from os.path import join

from pythonforandroid.recipe import PyProjectRecipe


class AioquicRecipe(PyProjectRecipe):
    version = '1.3.0'
    url = 'https://files.pythonhosted.org/packages/source/a/aioquic/aioquic-{version}.tar.gz'
    depends = ['openssl', 'cryptography', 'pylsqpack']

    def get_recipe_env(self, arch, **kwargs):
        env = super().get_recipe_env(arch, **kwargs)
        openssl = self.get_recipe('openssl', self.ctx)
        directory = openssl.get_build_dir(arch.arch)
        env['CFLAGS'] += ' -I' + join(directory, 'include')
        env['LDFLAGS'] += ' -L' + directory
        return env


recipe = AioquicRecipe()
