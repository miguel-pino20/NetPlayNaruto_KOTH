from pythonforandroid.recipes.cryptography import CryptographyRecipe


class AndroidCryptographyRecipe(CryptographyRecipe):
    def get_recipe_env(self, arch, **kwargs):
        env = super().get_recipe_env(arch, **kwargs)
        # Android can load the interpreter with local symbol visibility. Give
        # the Rust extension its own dependency on the bundled Python library.
        python = self.ctx.python_recipe
        env['RUSTFLAGS'] += f' -C link-arg=-lpython{python.link_version}'
        return env


recipe = AndroidCryptographyRecipe()
