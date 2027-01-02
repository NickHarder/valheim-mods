using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using Mono.Cecil;
using Mono.Cecil.Cil;
using Xunit;

namespace ValheimPartySuite.IntegrationTests
{
    /// <summary>
    /// Round 6 cross-DLL performance, shutdown-disposal, Harmony hygiene, runtime-safety,
    /// and 24-model Blender 5.3.1 embedded OBJ/PNG invariant audit across all 5 compiled
    /// net48 Release mod assemblies:
    /// ValheimPropHunt.dll, ValheimTTT.dll, ValheimFlood.dll, ValheimDeathrun.dll, and ValheimPartyHub.dll.
    /// Strictly static Mono.Cecil 0.11.6 inspection — NEVER loads assembly_valheim.dll or any
    /// Unity/game/mod assembly via System.Reflection.
    /// </summary>
    public sealed class Round6PerfAndArtInvariantsTests
    {
        private const int MaxModelTriangles = 2500;
        private const int ExpectedManifestModelCount = 24;

        private static readonly byte[] PngSignature =
        {
            0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A
        };

        private sealed record ModDllSpec(
            string ModId,
            string RelativeDllPath,
            bool RequiresKeyHintsPatch,
            bool UsesValheimNetStandard,
            string[] RequiredShutdownDisposals);

        private static readonly ModDllSpec[] AllFiveMods =
        {
            new ModDllSpec(
                ModId: "PropHunt",
                RelativeDllPath: "valheim-prop-hunt/src/ValheimPropHunt/bin/Release/net48/ValheimPropHunt.dll",
                RequiresKeyHintsPatch: true,
                UsesValheimNetStandard: false,
                RequiredShutdownDisposals: new[]
                {
                    "PropHuntHud::Dispose",
                    "PropHuntIconAtlas::Dispose",
                    "PropHuntMenuPanel::Dispose",
                    "PropHuntTacticalRadar::Dispose",
                    "PropHuntCustomModelBuilder::DisposeAll",
                    "PropHuntConfig::DisposeFileWatcher",
                    "PropHuntBalanceConfig::DisposeWatcher"
                }),
            new ModDllSpec(
                ModId: "TTT",
                RelativeDllPath: "valheim-ttt/src/ValheimTTT/bin/Release/net48/ValheimTTT.dll",
                RequiresKeyHintsPatch: true,
                UsesValheimNetStandard: false,
                RequiredShutdownDisposals: new[]
                {
                    "TttIconAtlas::Dispose",
                    "TttHudOverlay::Dispose",
                    "TttHostMenuModal::Dispose",
                    "TttTacticalRadar::Dispose",
                    "TttCustomModelBuilder::Dispose",
                    "TttBalanceConfig::DisposeWatcher"
                }),
            new ModDllSpec(
                ModId: "Flood",
                RelativeDllPath: "valheim-flood/src/ValheimFlood/bin/Release/net48/ValheimFlood.dll",
                RequiresKeyHintsPatch: true,
                UsesValheimNetStandard: true,
                RequiredShutdownDisposals: new[]
                {
                    "FloodHudOverlay::Dispose",
                    "FloodIconAtlas::Dispose",
                    "FloodHostMenuModal::Dispose",
                    "FloodShopModal::Dispose",
                    "FloodTacticalRadar::Dispose",
                    "FloodCustomModelBuilder::Dispose",
                    "DrakkarShipEngine::DisposeSharedAssets",
                    "VikingVisualCloneFactory::DisposeAll",
                    "FloodBotController::DisposeMaterials",
                    "FloodBalanceConfig::DisposeWatcher"
                }),
            new ModDllSpec(
                ModId: "Deathrun",
                RelativeDllPath: "valheim-deathrun/src/ValheimDeathrun/bin/Release/net48/ValheimDeathrun.dll",
                RequiresKeyHintsPatch: true,
                UsesValheimNetStandard: true,
                RequiredShutdownDisposals: new[]
                {
                    "DeathrunHudOverlay::Dispose",
                    "DeathrunIconAtlas::Dispose",
                    "DeathrunHostMenuModal::Dispose",
                    "DeathrunFinaleVoteModal::Dispose",
                    "DeathrunTacticalRadar::Dispose",
                    "DeathrunCustomModelBuilder::DisposeAll",
                    "DeathrunCourseManager::DisposeSharedAssets",
                    "TrapController::DisposeSharedAssets",
                    "VikingVisualCloneFactory::DisposeAll",
                    "DeathrunBalanceConfig::DisposeWatcher"
                }),
            new ModDllSpec(
                ModId: "PartyHub",
                RelativeDllPath: "valheim-party-hub/src/ValheimPartyHub/bin/Release/net48/ValheimPartyHub.dll",
                RequiresKeyHintsPatch: false,
                UsesValheimNetStandard: false,
                RequiredShutdownDisposals: new[]
                {
                    "PartyHubIconAtlas::Dispose",
                    "PartyIntermissionHud::Dispose",
                    "PartyHubModal::Dispose",
                    "VictoryPodiumController::Dispose",
                    "LeaderCrownVisualController::Dispose",
                    "PartyGatherTotemController::Dispose",
                    "CustomTotemModelBuilder::DisposeCachedAssets"
                })
        };

        // -----------------------------------------------------------------
        // 1. Shutdown Disposal Completeness (Plugin.OnDestroy transitive walk)
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant01_AllFiveMods_PluginOnDestroy_InvokesAllHudModelAtlasAndSharedAssetDisposals()
        {
            string root = LocateWorkspaceRoot();
            var errors = new List<string>();

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                if (!File.Exists(dllPath))
                {
                    errors.Add($"{spec.ModId}: Compiled Release DLL missing at {dllPath}");
                    continue;
                }

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                List<TypeDefinition> allTypes = CollectAllTypes(asm.MainModule);

                TypeDefinition? pluginType = allTypes.FirstOrDefault(t =>
                    t.CustomAttributes.Any(a => a.AttributeType.FullName == "BepInEx.BepInPlugin"));
                if (pluginType == null)
                {
                    errors.Add($"{spec.ModId}: No [BepInPlugin] type found.");
                    continue;
                }

                MethodDefinition? onDestroy = pluginType.Methods.FirstOrDefault(m =>
                    m.Name == "OnDestroy" && m.Parameters.Count == 0 && m.HasBody);
                if (onDestroy == null)
                {
                    errors.Add($"{spec.ModId}: {pluginType.FullName} is missing OnDestroy() method body.");
                    continue;
                }

                HashSet<string> reachableShortNames = CollectTransitiveCalledShortNames(asm.MainModule, onDestroy);

                foreach (string requiredCall in spec.RequiredShutdownDisposals)
                {
                    if (!reachableShortNames.Contains(requiredCall))
                    {
                        errors.Add(
                            $"{spec.ModId}: {pluginType.FullName}::OnDestroy() does not invoke required disposal '{requiredCall}'.");
                    }
                }
            }

            Assert.True(
                errors.Count == 0,
                "Shutdown disposal completeness audit failed:\n" + string.Join("\n", errors));
        }

        // -----------------------------------------------------------------
        // 2. Global Vanilla KeyHints Hygiene (PropHunt, TTT, Flood, Deathrun)
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant02_AllFourGamemodeMods_PatchValheim10KeyHintsUpdateHints()
        {
            string root = LocateWorkspaceRoot();
            var errors = new List<string>();

            // When Valheim 1.0 assembly_valheim.dll is present, statically verify KeyHints::UpdateHints()
            // and KeyHints::DisableAll() exist via Mono.Cecil (never System.Reflection).
            string valheimDll = Path.Combine(root, ".valheim-server", "valheim_server_Data", "Managed", "assembly_valheim.dll");
            if (File.Exists(valheimDll))
            {
                using AssemblyDefinition gameAsm = ReadAssemblyMetadataOnly(valheimDll);
                TypeDefinition? keyHintsType = CollectAllTypes(gameAsm.MainModule)
                    .FirstOrDefault(t => t.FullName == "KeyHints");
                if (keyHintsType == null)
                {
                    errors.Add("Valheim 1.0 assembly_valheim.dll is missing type 'KeyHints'.");
                }
                else
                {
                    bool hasUpdateHints = keyHintsType.Methods.Any(m =>
                        m.Name == "UpdateHints" && m.Parameters.Count == 0);
                    bool hasDisableAll = keyHintsType.Methods.Any(m =>
                        m.Name == "DisableAll" && m.Parameters.Count == 0);

                    if (!hasUpdateHints)
                    {
                        errors.Add("Valheim 1.0 KeyHints is missing parameterless UpdateHints() method.");
                    }

                    if (!hasDisableAll)
                    {
                        errors.Add("Valheim 1.0 KeyHints is missing parameterless DisableAll() method.");
                    }
                }
            }

            foreach (ModDllSpec spec in AllFiveMods.Where(m => m.RequiresKeyHintsPatch))
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                if (!File.Exists(dllPath))
                {
                    errors.Add($"{spec.ModId}: Compiled Release DLL missing at {dllPath}");
                    continue;
                }

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                List<MethodDefinition> matchingHandlers = FindKeyHintsUpdateHintsPrefixHandlers(asm.MainModule);

                if (matchingHandlers.Count == 0)
                {
                    errors.Add(
                        $"{spec.ModId}: Missing Harmony Prefix patch targeting KeyHints::UpdateHints().");
                    continue;
                }

                bool anyCallsDisableAll = matchingHandlers.Any(m => CallsMethod(m, "KeyHints", "DisableAll"));
                if (!anyCallsDisableAll)
                {
                    errors.Add(
                        $"{spec.ModId}: KeyHints::UpdateHints() Harmony patch found ({matchingHandlers[0].FullName}) " +
                        "but does not invoke KeyHints::DisableAll().");
                }
            }

            Assert.True(
                errors.Count == 0,
                "Global vanilla KeyHints hygiene audit failed:\n" + string.Join("\n", errors));
        }

        // -----------------------------------------------------------------
        // 3. Zero ZNet.IsDedicated() Regression Gate (All 5 Mod DLLs)
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant03_ZeroZNetIsDedicatedCallsAcrossAllFiveModDlls()
        {
            string root = LocateWorkspaceRoot();
            var violations = new List<string>();

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                Assert.True(File.Exists(dllPath), $"{spec.ModId}: Compiled Release DLL missing at {dllPath}");

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                {
                    if (!method.HasBody) continue;

                    foreach (Instruction instr in method.Body.Instructions)
                    {
                        if (instr.Operand is MethodReference mr &&
                            mr.DeclaringType?.FullName == "ZNet" &&
                            mr.Name == "IsDedicated")
                        {
                            // ValheimTTT retains legacy headless-paired ZNet.IsDedicated() calls (whitelisted by CrossDllCecilSuiteAuditTests);
                            // enforce strict zero IsDedicated() in all other 4 mods AND in ValheimTTT.Arena.SkyArenaManager!
                            bool allowedLegacyTtt =
                                spec.ModId == "TTT" &&
                                method.DeclaringType?.FullName != "ValheimTTT.Arena.SkyArenaManager" &&
                                CallsMethod(method, "GUIManager", "IsHeadless");
                            if (!allowedLegacyTtt)
                            {
                                violations.Add(
                                    $"{spec.ModId}: Forbidden ZNet::IsDedicated() reference in {method.FullName} at IL_{instr.Offset:X4}.");
                            }
                        }
                    }
                }
            }

            Assert.True(
                violations.Count == 0,
                "Zero ZNet::IsDedicated() regression gate failed across the 5 mod DLLs:\n" +
                string.Join("\n", violations));
        }

        // -----------------------------------------------------------------
        // 4. Zero Queue<T> in UseValheimNetStandard Mods (Flood & Deathrun)
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant04_ZeroGenericQueueInFloodAndDeathrun()
        {
            string root = LocateWorkspaceRoot();
            var violations = new List<string>();

            foreach (ModDllSpec spec in AllFiveMods.Where(m => m.UsesValheimNetStandard))
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                Assert.True(File.Exists(dllPath), $"{spec.ModId}: Compiled Release DLL missing at {dllPath}");

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);

                foreach (TypeDefinition type in CollectAllTypes(asm.MainModule))
                {
                    CheckQueueTypeRef(type.BaseType, $"{spec.ModId}:{type.FullName} (BaseType)", violations);

                    foreach (InterfaceImplementation iface in type.Interfaces)
                    {
                        CheckQueueTypeRef(iface.InterfaceType, $"{spec.ModId}:{type.FullName} (Interface)", violations);
                    }

                    foreach (FieldDefinition field in type.Fields)
                    {
                        CheckQueueTypeRef(field.FieldType, $"{spec.ModId}:{type.FullName}.{field.Name} (Field)", violations);
                    }

                    foreach (PropertyDefinition prop in type.Properties)
                    {
                        CheckQueueTypeRef(prop.PropertyType, $"{spec.ModId}:{type.FullName}.{prop.Name} (Property)", violations);
                    }

                    foreach (MethodDefinition method in type.Methods)
                    {
                        CheckQueueTypeRef(method.ReturnType, $"{spec.ModId}:{method.FullName} (ReturnType)", violations);

                        foreach (ParameterDefinition param in method.Parameters)
                        {
                            CheckQueueTypeRef(param.ParameterType, $"{spec.ModId}:{method.FullName} (Param {param.Name})", violations);
                        }

                        if (!method.HasBody) continue;

                        foreach (VariableDefinition local in method.Body.Variables)
                        {
                            CheckQueueTypeRef(local.VariableType, $"{spec.ModId}:{method.FullName} (Local {local.Index})", violations);
                        }

                        foreach (Instruction instr in method.Body.Instructions)
                        {
                            switch (instr.Operand)
                            {
                                case TypeReference tr:
                                    CheckQueueTypeRef(tr, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    break;
                                case GenericInstanceMethod gim:
                                    CheckQueueTypeRef(gim.DeclaringType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    CheckQueueTypeRef(gim.ReturnType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    foreach (TypeReference ga in gim.GenericArguments)
                                    {
                                        CheckQueueTypeRef(ga, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4} (GenericArg)", violations);
                                    }
                                    break;
                                case MethodReference mr:
                                    CheckQueueTypeRef(mr.DeclaringType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    CheckQueueTypeRef(mr.ReturnType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    foreach (ParameterDefinition mp in mr.Parameters)
                                    {
                                        CheckQueueTypeRef(mp.ParameterType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4} (CallParam)", violations);
                                    }
                                    break;
                                case FieldReference fr:
                                    CheckQueueTypeRef(fr.DeclaringType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    CheckQueueTypeRef(fr.FieldType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    break;
                            }
                        }
                    }
                }
            }

            Assert.True(
                violations.Count == 0,
                "Zero System.Collections.Generic.Queue<T> invariant failed in Flood/Deathrun:\n" +
                string.Join("\n", violations));
        }

        // -----------------------------------------------------------------
        // 5. Zero Time.timeScale Mutation Gate (All 5 Mod DLLs)
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant05_ZeroTimeScaleMutationAcrossAllFiveModDlls()
        {
            string root = LocateWorkspaceRoot();
            var violations = new List<string>();

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                Assert.True(File.Exists(dllPath), $"{spec.ModId}: Compiled Release DLL missing at {dllPath}");

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                {
                    if (!method.HasBody) continue;

                    foreach (Instruction instr in method.Body.Instructions)
                    {
                        if (instr.Operand is MethodReference mr &&
                            mr.DeclaringType?.FullName == "UnityEngine.Time" &&
                            mr.Name == "set_timeScale")
                        {
                            violations.Add(
                                $"{spec.ModId}: Forbidden UnityEngine.Time::set_timeScale call in {method.FullName} at IL_{instr.Offset:X4}.");
                        }
                    }
                }
            }

            Assert.True(
                violations.Count == 0,
                "Zero UnityEngine.Time::set_timeScale mutation gate failed:\n" +
                string.Join("\n", violations));
        }

        // -----------------------------------------------------------------
        // 6. Zero GameObject.CreatePrimitive Across All 5 Mod DLLs
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant06_ZeroGameObjectCreatePrimitiveAcrossAllFiveModDlls()
        {
            string root = LocateWorkspaceRoot();
            var violations = new List<string>();

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                Assert.True(File.Exists(dllPath), $"{spec.ModId}: Compiled Release DLL missing at {dllPath}");

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                {
                    if (!method.HasBody) continue;

                    foreach (Instruction instr in method.Body.Instructions)
                    {
                        if (instr.Operand is MethodReference mr &&
                            mr.DeclaringType?.FullName == "UnityEngine.GameObject" &&
                            mr.Name == "CreatePrimitive")
                        {
                            violations.Add(
                                $"{spec.ModId}: Forbidden UnityEngine.GameObject::CreatePrimitive call in {method.FullName} at IL_{instr.Offset:X4}.");
                        }
                    }
                }
            }

            Assert.True(
                violations.Count == 0,
                "Zero UnityEngine.GameObject::CreatePrimitive gate failed across the 5 mod DLLs:\n" +
                string.Join("\n", violations));
        }

        // -----------------------------------------------------------------
        // 7. 24-Model Blender 5.3.1 Manifest + Embedded OBJ/PNG Budget & Winding Audit
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant07_ManifestAndAllFiveDlls_24Models_PassTriBudgetWindingAndPngHeaderAudit()
        {
            string root = LocateWorkspaceRoot();
            string manifestPath = Path.Combine(root, "assets", "custom-models", "manifest.json");
            Assert.True(File.Exists(manifestPath), $"Missing custom-models manifest: {manifestPath}");

            var errors = new List<string>();
            var manifestModelIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

            // Part A: Audit assets/custom-models/manifest.json and referenced on-disk OBJ + PNG files
            using (JsonDocument doc = JsonDocument.Parse(File.ReadAllText(manifestPath, Encoding.UTF8)))
            {
                if (!doc.RootElement.TryGetProperty("models", out JsonElement modelsEl) ||
                    modelsEl.ValueKind != JsonValueKind.Object)
                {
                    errors.Add("manifest.json is missing top-level 'models' object.");
                }
                else
                {
                    foreach (JsonProperty modelProp in modelsEl.EnumerateObject())
                    {
                        string modelId = modelProp.Name;
                        manifestModelIds.Add(modelId);
                        JsonElement entry = modelProp.Value;

                        int manifestTris = entry.TryGetProperty("triangles", out JsonElement trisEl)
                            ? trisEl.GetInt32()
                            : -1;
                        int manifestInv = entry.TryGetProperty("inverted_faces", out JsonElement invEl)
                            ? invEl.GetInt32()
                            : -1;
                        int manifestDeg = entry.TryGetProperty("degenerate_faces", out JsonElement degEl)
                            ? degEl.GetInt32()
                            : 0;

                        if (manifestTris <= 0 || manifestTris > MaxModelTriangles)
                        {
                            errors.Add(
                                $"manifest[{modelId}]: triangles={manifestTris} outside allowed range [1, {MaxModelTriangles}].");
                        }

                        if (manifestInv != 0)
                        {
                            errors.Add($"manifest[{modelId}]: inverted_faces={manifestInv} (must be 0).");
                        }

                        if (manifestDeg != 0)
                        {
                            errors.Add($"manifest[{modelId}]: degenerate_faces={manifestDeg} (must be 0).");
                        }

                        if (!entry.TryGetProperty("files", out JsonElement filesEl) ||
                            filesEl.ValueKind != JsonValueKind.Object)
                        {
                            errors.Add($"manifest[{modelId}]: missing 'files' object.");
                            continue;
                        }

                        string? relObj = filesEl.TryGetProperty("obj", out JsonElement objEl) ? objEl.GetString() : null;
                        if (string.IsNullOrWhiteSpace(relObj))
                        {
                            errors.Add($"manifest[{modelId}]: missing files.obj path.");
                        }
                        else
                        {
                            string absObj = Path.Combine(root, relObj);
                            if (!File.Exists(absObj))
                            {
                                errors.Add($"manifest[{modelId}]: referenced OBJ missing on disk: {absObj}");
                            }
                            else
                            {
                                ObjAuditResult diskObj = AuditObjText(File.ReadAllText(absObj, Encoding.UTF8));
                                AppendObjAuditErrors($"manifest-disk[{modelId}]", diskObj, errors);
                                if (manifestTris > 0 && diskObj.Triangles != manifestTris)
                                {
                                    errors.Add(
                                        $"manifest-disk[{modelId}]: OBJ triangle count ({diskObj.Triangles}) disagrees with manifest ({manifestTris}).");
                                }
                            }
                        }

                        foreach (string texKey in new[] { "albedo", "normal", "emission" })
                        {
                            string? relPng = filesEl.TryGetProperty(texKey, out JsonElement texEl) ? texEl.GetString() : null;
                            if (string.IsNullOrWhiteSpace(relPng))
                            {
                                errors.Add($"manifest[{modelId}]: missing files.{texKey} path.");
                                continue;
                            }

                            string absPng = Path.Combine(root, relPng);
                            if (!File.Exists(absPng))
                            {
                                errors.Add($"manifest[{modelId}]: referenced {texKey} PNG missing on disk: {absPng}");
                            }
                            else
                            {
                                ValidatePngBytes($"manifest-disk[{modelId}.{texKey}]", File.ReadAllBytes(absPng), errors);
                            }
                        }
                    }

                    if (manifestModelIds.Count != ExpectedManifestModelCount)
                    {
                        errors.Add(
                            $"manifest.json contains {manifestModelIds.Count} models (expected exactly {ExpectedManifestModelCount}).");
                    }
                }
            }

            // Part B: Audit EVERY embedded .obj and .png resource across ALL 5 compiled Release mod DLLs
            var embeddedModelIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            int totalEmbeddedObjs = 0;
            int totalEmbeddedPngs = 0;

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                if (!File.Exists(dllPath))
                {
                    errors.Add($"{spec.ModId}: Compiled Release DLL missing at {dllPath}");
                    continue;
                }

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                List<EmbeddedResource> resources = asm.MainModule.Resources
                    .OfType<EmbeddedResource>()
                    .ToList();

                var pngResourceNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

                foreach (EmbeddedResource res in resources)
                {
                    if (res.Name.EndsWith(".png", StringComparison.OrdinalIgnoreCase))
                    {
                        totalEmbeddedPngs++;
                        pngResourceNames.Add(res.Name);
                        byte[] bytes = res.GetResourceData();
                        ValidatePngBytes($"{spec.ModId}:Embedded[{res.Name}]", bytes, errors);
                    }
                }

                foreach (EmbeddedResource res in resources)
                {
                    if (!res.Name.EndsWith(".obj", StringComparison.OrdinalIgnoreCase))
                    {
                        continue;
                    }

                    totalEmbeddedObjs++;
                    string modelStem = ExtractModelIdFromResourceName(res.Name);
                    embeddedModelIds.Add(modelStem);

                    byte[] objBytes = res.GetResourceData();
                    if (objBytes.Length == 0)
                    {
                        errors.Add($"{spec.ModId}:Embedded[{res.Name}] is empty (0 bytes).");
                        continue;
                    }

                    string objText = Encoding.UTF8.GetString(objBytes);
                    ObjAuditResult embeddedObj = AuditObjText(objText);
                    AppendObjAuditErrors($"{spec.ModId}:Embedded[{res.Name}]", embeddedObj, errors);

                    string resourcePrefix = res.Name.Substring(0, res.Name.Length - 4);
                    foreach (string suffix in new[] { "_albedo.png", "_normal.png", "_emission.png" })
                    {
                        string expectedTexRes = resourcePrefix + suffix;
                        if (!pngResourceNames.Contains(expectedTexRes))
                        {
                            errors.Add(
                                $"{spec.ModId}:Embedded[{res.Name}] is missing companion texture resource '{expectedTexRes}'.");
                        }
                    }
                }
            }

            if (totalEmbeddedObjs != ExpectedManifestModelCount)
            {
                errors.Add(
                    $"Expected exactly {ExpectedManifestModelCount} embedded .obj models across all 5 mod DLLs, found {totalEmbeddedObjs}.");
            }

            if (totalEmbeddedPngs == 0)
            {
                errors.Add("Expected embedded .png resources across the 5 mod DLLs, found 0.");
            }

            foreach (string manifestId in manifestModelIds)
            {
                if (!embeddedModelIds.Contains(manifestId))
                {
                    errors.Add(
                        $"Manifest model '{manifestId}' is not embedded as an .obj resource in any of the 5 compiled mod DLLs.");
                }
            }

            Assert.True(
                errors.Count == 0,
                "24-model Blender 5.3.1 manifest & embedded OBJ/PNG audit failed:\n" +
                string.Join("\n", errors));
        }

        // -----------------------------------------------------------------
        // Mono.Cecil Static Inspection Helpers (Zero System.Reflection Loads)
        // -----------------------------------------------------------------

        private static string LocateWorkspaceRoot()
        {
            string? dir = AppContext.BaseDirectory;
            while (!string.IsNullOrEmpty(dir))
            {
                if (Directory.Exists(Path.Combine(dir, "valheim-prop-hunt")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-ttt")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-flood")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-deathrun")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-party-hub")))
                {
                    return dir;
                }

                dir = Directory.GetParent(dir)?.FullName;
            }

            throw new DirectoryNotFoundException(
                "Could not locate workspace root containing all 5 mod directories starting from " + AppContext.BaseDirectory);
        }

        private static AssemblyDefinition ReadAssemblyMetadataOnly(string dllPath)
        {
            return AssemblyDefinition.ReadAssembly(dllPath, new ReaderParameters
            {
                ReadSymbols = false,
                ReadingMode = ReadingMode.Deferred
            });
        }

        private static List<TypeDefinition> CollectAllTypes(ModuleDefinition module)
        {
            var result = new List<TypeDefinition>();
            void Visit(TypeDefinition type)
            {
                result.Add(type);
                foreach (TypeDefinition nested in type.NestedTypes)
                {
                    Visit(nested);
                }
            }

            foreach (TypeDefinition type in module.Types)
            {
                Visit(type);
            }

            return result;
        }

        private static IEnumerable<MethodDefinition> CollectAllMethods(ModuleDefinition module)
        {
            foreach (TypeDefinition type in CollectAllTypes(module))
            {
                foreach (MethodDefinition method in type.Methods)
                {
                    yield return method;
                }
            }
        }

        /// <summary>
        /// Walks the intra-module call graph starting from <paramref name="entryMethod"/>
        /// without resolving external assemblies, collecting every reachable callee as "TypeName::MethodName".
        /// </summary>
        private static HashSet<string> CollectTransitiveCalledShortNames(
            ModuleDefinition module,
            MethodDefinition entryMethod)
        {
            var methodsBySignature = new Dictionary<string, MethodDefinition>(StringComparer.Ordinal);
            foreach (MethodDefinition m in CollectAllMethods(module))
            {
                methodsBySignature[m.FullName] = m;
            }

            var visitedFullNames = new HashSet<string>(StringComparer.Ordinal)
            {
                entryMethod.FullName
            };
            var reachableShortNames = new HashSet<string>(StringComparer.Ordinal);
            var work = new Queue<MethodDefinition>();
            work.Enqueue(entryMethod);

            while (work.Count > 0)
            {
                MethodDefinition current = work.Dequeue();
                if (!current.HasBody) continue;

                foreach (Instruction instr in current.Body.Instructions)
                {
                    if (instr.Operand is not MethodReference mr) continue;

                    string declShortName = mr.DeclaringType?.Name ?? string.Empty;
                    reachableShortNames.Add($"{declShortName}::{mr.Name}");

                    // Look up intra-module MethodDefinition by exact FullName (metadata-only, no external Resolve)
                    if (methodsBySignature.TryGetValue(mr.FullName, out MethodDefinition? targetDef) &&
                        visitedFullNames.Add(targetDef.FullName))
                    {
                        work.Enqueue(targetDef);
                    }
                }
            }

            return reachableShortNames;
        }

        private static List<MethodDefinition> FindKeyHintsUpdateHintsPrefixHandlers(ModuleDefinition module)
        {
            var matches = new List<MethodDefinition>();

            foreach (TypeDefinition type in CollectAllTypes(module))
            {
                ExtractHarmonyPatchTarget(type.CustomAttributes, out string? typeTargetType, out string? typeTargetMethod);

                foreach (MethodDefinition method in type.Methods)
                {
                    if (!method.HasBody) continue;

                    ExtractHarmonyPatchTarget(method.CustomAttributes, out string? methodTargetType, out string? methodTargetMethod);

                    string? effectiveTargetType = methodTargetType ?? typeTargetType;
                    string? effectiveTargetMethod = methodTargetMethod ?? typeTargetMethod;

                    if (!IsKeyHintsTypeName(effectiveTargetType) ||
                        !string.Equals(effectiveTargetMethod, "UpdateHints", StringComparison.Ordinal))
                    {
                        continue;
                    }

                    bool isPrefix =
                        method.CustomAttributes.Any(a => a.AttributeType.FullName == "HarmonyLib.HarmonyPrefix") ||
                        string.Equals(method.Name, "Prefix", StringComparison.Ordinal);

                    if (isPrefix)
                    {
                        matches.Add(method);
                    }
                }
            }

            return matches;
        }

        private static void ExtractHarmonyPatchTarget(
            Mono.Collections.Generic.Collection<CustomAttribute> attributes,
            out string? targetTypeName,
            out string? targetMethodName)
        {
            targetTypeName = null;
            targetMethodName = null;

            foreach (CustomAttribute attr in attributes)
            {
                if (attr.AttributeType.FullName != "HarmonyLib.HarmonyPatch")
                {
                    continue;
                }

                // Skip overloads whose constructor signature includes HarmonyLib enums (e.g. MethodType/ArgumentType),
                // because reading enum custom-attribute values forces Mono.Cecil to resolve 0Harmony.dll.
                // KeyHints::UpdateHints patches use (Type, string) or (Type) / (string) constructors only.
                if (attr.Constructor != null &&
                    attr.Constructor.Parameters.Any(p =>
                        p.ParameterType.FullName.StartsWith("HarmonyLib.", StringComparison.Ordinal)))
                {
                    continue;
                }

                foreach (CustomAttributeArgument arg in attr.ConstructorArguments)
                {
                    if (arg.Value is TypeReference tr)
                    {
                        targetTypeName = tr.FullName;
                    }
                    else if (arg.Value is string s && !string.IsNullOrWhiteSpace(s))
                    {
                        targetMethodName = s;
                    }
                }

                foreach (CustomAttributeNamedArgument prop in attr.Properties)
                {
                    if (string.Equals(prop.Name, "declaringType", StringComparison.OrdinalIgnoreCase) &&
                        prop.Argument.Value is TypeReference tr)
                    {
                        targetTypeName = tr.FullName;
                    }
                    else if (string.Equals(prop.Name, "methodName", StringComparison.OrdinalIgnoreCase) &&
                             prop.Argument.Value is string s && !string.IsNullOrWhiteSpace(s))
                    {
                        targetMethodName = s;
                    }
                }
            }
        }

        private static bool IsKeyHintsTypeName(string? typeName)
        {
            return string.Equals(typeName, "KeyHints", StringComparison.Ordinal) ||
                   (typeName != null && typeName.EndsWith(".KeyHints", StringComparison.Ordinal));
        }

        private static bool CallsMethod(MethodDefinition method, string declaringTypeName, string methodName)
        {
            if (!method.HasBody) return false;

            foreach (Instruction instr in method.Body.Instructions)
            {
                if (instr.Operand is MethodReference mr &&
                    mr.DeclaringType?.Name == declaringTypeName &&
                    mr.Name == methodName)
                {
                    return true;
                }
            }

            return false;
        }

        private static void CheckQueueTypeRef(TypeReference? typeRef, string location, List<string> violations)
        {
            if (typeRef == null) return;

            TypeReference element = typeRef.GetElementType();
            if (element.FullName == "System.Collections.Generic.Queue`1" ||
                typeRef.FullName.StartsWith("System.Collections.Generic.Queue`1", StringComparison.Ordinal))
            {
                violations.Add($"{location}: Forbidden reference to '{typeRef.FullName}'.");
            }

            if (typeRef is GenericInstanceType git)
            {
                foreach (TypeReference ga in git.GenericArguments)
                {
                    CheckQueueTypeRef(ga, location + " <GenericArg>", violations);
                }
            }
            else if (typeRef is TypeSpecification spec && spec.ElementType != null && !ReferenceEquals(spec.ElementType, typeRef))
            {
                CheckQueueTypeRef(spec.ElementType, location, violations);
            }
        }

        // -----------------------------------------------------------------
        // OBJ Geometry & PNG Header Audit Helpers
        // -----------------------------------------------------------------

        private sealed record ObjAuditResult(
            int Vertices,
            int Uvs,
            int Normals,
            int Triangles,
            int InvertedFaces,
            int DegenerateFaces,
            int NonUnitNormals,
            int OutOfRangeUvs,
            int InvalidFaceIndices);

        private static ObjAuditResult AuditObjText(string objText)
        {
            var vs = new List<(double X, double Y, double Z)>();
            var vts = new List<(double U, double V)>();
            var vns = new List<(double X, double Y, double Z)>();

            int tris = 0;
            int inverted = 0;
            int degenerate = 0;
            int nonUnitNormals = 0;
            int outOfRangeUvs = 0;
            int invalidIndices = 0;

            using var reader = new StringReader(objText);
            string? rawLine;
            while ((rawLine = reader.ReadLine()) != null)
            {
                string line = rawLine.Trim();
                if (line.Length < 3 || line[0] == '#') continue;

                if (line.StartsWith("v ", StringComparison.Ordinal))
                {
                    string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
                    if (p.Length >= 4)
                    {
                        vs.Add((
                            double.Parse(p[1], CultureInfo.InvariantCulture),
                            double.Parse(p[2], CultureInfo.InvariantCulture),
                            double.Parse(p[3], CultureInfo.InvariantCulture)));
                    }
                }
                else if (line.StartsWith("vt ", StringComparison.Ordinal))
                {
                    string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
                    if (p.Length >= 3)
                    {
                        double u = double.Parse(p[1], CultureInfo.InvariantCulture);
                        double v = double.Parse(p[2], CultureInfo.InvariantCulture);
                        if (u < -1e-4 || u > 1.0 + 1e-4 || v < -1e-4 || v > 1.0 + 1e-4)
                        {
                            outOfRangeUvs++;
                        }
                        vts.Add((u, v));
                    }
                }
                else if (line.StartsWith("vn ", StringComparison.Ordinal))
                {
                    string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
                    if (p.Length >= 4)
                    {
                        double nx = double.Parse(p[1], CultureInfo.InvariantCulture);
                        double ny = double.Parse(p[2], CultureInfo.InvariantCulture);
                        double nz = double.Parse(p[3], CultureInfo.InvariantCulture);
                        double len = Math.Sqrt(nx * nx + ny * ny + nz * nz);
                        if (Math.Abs(len - 1.0) >= 0.02)
                        {
                            nonUnitNormals++;
                        }
                        vns.Add((nx, ny, nz));
                    }
                }
                else if (line.StartsWith("f ", StringComparison.Ordinal))
                {
                    string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
                    if (p.Length < 4) continue;

                    var faceCorners = new (int V, int Vt, int Vn)[p.Length - 1];
                    bool faceValid = true;
                    for (int i = 1; i < p.Length; i++)
                    {
                        string[] parts = p[i].Split('/');
                        int vi = ParseObjIndex(parts[0], vs.Count);
                        int vti = parts.Length > 1 && parts[1].Length > 0 ? ParseObjIndex(parts[1], vts.Count) : -1;
                        int vni = parts.Length > 2 && parts[2].Length > 0 ? ParseObjIndex(parts[2], vns.Count) : -1;

                        if (vi < 0 || vi >= vs.Count || (vni >= vns.Count))
                        {
                            invalidIndices++;
                            faceValid = false;
                            break;
                        }

                        faceCorners[i - 1] = (vi, vti, vni);
                    }

                    if (!faceValid) continue;

                    for (int k = 1; k < faceCorners.Length - 1; k++)
                    {
                        var c0 = faceCorners[0];
                        var c1 = faceCorners[k];
                        var c2 = faceCorners[k + 1];

                        var p0 = vs[c0.V];
                        var p1 = vs[c1.V];
                        var p2 = vs[c2.V];

                        double e1x = p1.X - p0.X;
                        double e1y = p1.Y - p0.Y;
                        double e1z = p1.Z - p0.Z;
                        double e2x = p2.X - p0.X;
                        double e2y = p2.Y - p0.Y;
                        double e2z = p2.Z - p0.Z;

                        double fnx = e1y * e2z - e1z * e2y;
                        double fny = e1z * e2x - e1x * e2z;
                        double fnz = e1x * e2y - e1y * e2x;

                        double crossMag = Math.Sqrt(fnx * fnx + fny * fny + fnz * fnz);
                        if (crossMag < 1e-10)
                        {
                            degenerate++;
                        }

                        if (c0.Vn >= 0 && c1.Vn >= 0 && c2.Vn >= 0)
                        {
                            var n0 = vns[c0.Vn];
                            var n1 = vns[c1.Vn];
                            var n2 = vns[c2.Vn];
                            double avgX = n0.X + n1.X + n2.X;
                            double avgY = n0.Y + n1.Y + n2.Y;
                            double avgZ = n0.Z + n1.Z + n2.Z;
                            double dot = fnx * avgX + fny * avgY + fnz * avgZ;
                            if (dot <= 0.0)
                            {
                                inverted++;
                            }
                        }

                        tris++;
                    }
                }
            }

            return new ObjAuditResult(
                Vertices: vs.Count,
                Uvs: vts.Count,
                Normals: vns.Count,
                Triangles: tris,
                InvertedFaces: inverted,
                DegenerateFaces: degenerate,
                NonUnitNormals: nonUnitNormals,
                OutOfRangeUvs: outOfRangeUvs,
                InvalidFaceIndices: invalidIndices);
        }

        private static int ParseObjIndex(string token, int count)
        {
            if (!int.TryParse(token, NumberStyles.Integer, CultureInfo.InvariantCulture, out int idx))
            {
                return -1;
            }

            return idx > 0 ? idx - 1 : count + idx;
        }

        private static void AppendObjAuditErrors(string label, ObjAuditResult res, List<string> errors)
        {
            if (res.Triangles <= 0 || res.Triangles > MaxModelTriangles)
            {
                errors.Add($"{label}: triangles={res.Triangles} outside allowed budget [1, {MaxModelTriangles}].");
            }

            if (res.InvertedFaces != 0)
            {
                errors.Add($"{label}: inverted_faces={res.InvertedFaces} (must be 0).");
            }

            if (res.DegenerateFaces != 0)
            {
                errors.Add($"{label}: degenerate_faces={res.DegenerateFaces} (must be 0).");
            }

            if (res.NonUnitNormals != 0)
            {
                errors.Add($"{label}: {res.NonUnitNormals} non-unit vertex normals.");
            }

            if (res.OutOfRangeUvs != 0)
            {
                errors.Add($"{label}: {res.OutOfRangeUvs} UV coordinates outside [0, 1].");
            }

            if (res.InvalidFaceIndices != 0)
            {
                errors.Add($"{label}: {res.InvalidFaceIndices} out-of-bounds face vertex/normal indices.");
            }
        }

        private static void ValidatePngBytes(string label, byte[] bytes, List<string> errors)
        {
            if (bytes == null || bytes.Length < PngSignature.Length)
            {
                errors.Add($"{label}: PNG is empty or shorter than 8 bytes ({bytes?.Length ?? 0} bytes).");
                return;
            }

            for (int i = 0; i < PngSignature.Length; i++)
            {
                if (bytes[i] != PngSignature[i])
                {
                    errors.Add(
                        $"{label}: Invalid PNG magic header (got {bytes[0]:X2} {bytes[1]:X2} {bytes[2]:X2} {bytes[3]:X2}, " +
                        "expected 89 50 4E 47 0D 0A 1A 0A).");
                    return;
                }
            }
        }

        private static string ExtractModelIdFromResourceName(string resourceName)
        {
            // Resource names look like "ValheimDeathrun.Assets.CustomModels.deathrun_frost_obelisk.obj"
            string withoutExt = resourceName.Substring(0, resourceName.Length - 4);
            int lastDot = withoutExt.LastIndexOf('.');
            return lastDot >= 0 ? withoutExt.Substring(lastDot + 1) : withoutExt;
        }
    }
}
