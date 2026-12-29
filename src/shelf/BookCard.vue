<script setup>
import { computed } from "vue";
import { messages } from "/i18n.js";

const props = defineProps({ book: Object, locale: String, busy: Boolean, blocked: Boolean });
defineEmits(["open", "remove", "download"]);
const t = (key) => messages[props.locale][key] || key;
const date = computed(() =>
  new Date(props.book.updatedAt).toLocaleDateString(
    props.locale === "va" ? "ca-ES-valencia" : props.locale,
  ),
);
</script>

<template>
  <article class="book-card">
    <button class="book-open" :disabled="busy" @click="$emit('open', book)">
      {{ book.title }}
    </button>
    <p>{{ date }} · {{ book.pageCount }} {{ t("pages").toLowerCase() }}</p>
    <div v-if="blocked" class="book-blocked">
      <p>{{ t("bookBlockedHelp") }}</p>
      <button
        class="download-original"
        :disabled="busy"
        :aria-label="t('downloadOriginal') + ': ' + book.title"
        @click="$emit('download', book)"
      >
        {{ t("downloadOriginal") }}
      </button>
    </div>
    <button
      class="delete-book"
      :disabled="busy"
      :aria-label="t('deleteLabel') + ': ' + book.title"
      @click="$emit('remove', book)"
    >
      ×
    </button>
  </article>
</template>
